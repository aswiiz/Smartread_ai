"""Bridge to the local AI engine in services/ (OpenCV page tracking, OCR, TTS).

The engine's real contract: OCRService.extract_text() and TTSService.generate_audio()
return dicts with "success" and "error" keys; page tracking is stateful, one
PageTransitionDetector per camera stream. Heavy models load on first use.
"""
import atexit
import logging
import subprocess
import threading
from pathlib import Path

import cv2
from django.conf import settings

from app.services.config import VisionConfig
from app.services.ocr import HybridOCRManager, OCRService
from app.services.ocr.language_support import resolve_tessdata_dir, resolve_tesseract_cmd
from app.services.reading import PageHistory, PageTransitionDetector
from app.services.speech import TTSService
from app.services.speech.audio_generator import cleanup as cleanup_audio
from app.services.vision import VisionService
from app.services.vision.image_quality import shadow_and_tilt
from app.services.vision.preprocessing import detect_page as _detect_page

from . import providers, speech

log = logging.getLogger(__name__)
_lock = threading.Lock()
_ocr = None
_hybrid_ocr = None
_tts = None

# Process-wide duplicate memory, keyed by reading session. Cleared at logout.
history = PageHistory()


class OCRError(speech.SpeechError):
    """Structured OCR error with a machine-readable code and safe user message."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def new_tracker():
    """One per camera stream. Decides when a still, new page should be read."""
    vision = VisionService(VisionConfig(blur_threshold=settings.BLUR_THRESHOLD))
    return PageTransitionDetector(vision=vision, history=history)


def page_quality(tracker, frame):
    """Returns (sharp, bright) for a candidate frame."""
    sharp = tracker.vision.check_blur(frame)["is_sharp"]
    bright = tracker.vision.check_brightness(frame)["acceptable"]
    return bool(sharp), bool(bright)


def page_issues(frame):
    """Returns {'heavy_shadow': bool, 'tilted': bool}."""
    return shadow_and_tilt(frame)


def page_visible(frame):
    """Returns page visibility info using contour and full-frame heuristics."""
    return _detect_page(frame)


def _cloud_configured():
    return any(settings.AI_KEYS.get(name) for name in settings.OCR_PROVIDERS if name in providers.CLIENTS)


def _cloud_ocr_callback(image, language):
    h, w = image.shape[:2]
    scale = min(1.0, 2000 / max(h, w))
    if scale < 1:
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    good, jpg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not good:
        raise providers.ProviderError("could not encode image")
    return providers.cloud_ocr(
        jpg.tobytes(),
        language,
        settings.OCR_PROVIDERS,
        settings.AI_KEYS,
        settings.AI_MODELS,
        settings.AI_TIMEOUT,
    )


def _get_ocr():
    global _ocr
    with _lock:
        if _ocr is None:
            _ocr = OCRService()
    return _ocr


def get_hybrid_ocr():
    global _hybrid_ocr
    with _lock:
        if _hybrid_ocr is None:
            _hybrid_ocr = HybridOCRManager(
                easyocr_enabled=settings.EASYOCR_ENABLED,
                tesseract_enabled=settings.TESSERACT_ENABLED,
                cloud_ocr_enabled=settings.CLOUD_OCR_ENABLED,
                cloud_ocr_fallback=settings.CLOUD_OCR_FALLBACK,
                cloud_ocr_fn=_cloud_ocr_callback,
                cloud_configured=_cloud_configured(),
                confidence_threshold=settings.OCR_CONFIDENCE_THRESHOLD,
                tesseract_cmd=settings.TESSERACT_CMD,
                ocr_timeout=settings.OCR_TIMEOUT,
                allowed_languages=settings.OCR_LANGUAGES,
                easyocr_download=settings.EASYOCR_DOWNLOAD,
                orientation_correction=True,  # a blind reader may place the book upside down
            )
            atexit.register(_hybrid_ocr.close)
    return _hybrid_ocr


def _get_tts():
    global _tts
    with _lock:
        if _tts is None:
            _tts = TTSService(output_dir=settings.MEDIA_ROOT / "tts_tmp")
    return _tts


def _map_ocr_error(error_code, language, cloud_status=None):
    code = error_code or "ocr_failed"
    if code.startswith("language_model_missing"):
        return OCRError(
            "language_model_missing",
            f"OCR language model missing for '{language}'. Check Tesseract traineddata files.",
        )
    if code.startswith("no_engine_installed_for"):
        if cloud_status == "unavailable_no_credentials":
            return OCRError(
                "ocr_engine_unavailable",
                f"No OCR engine is available for '{language}' and cloud fallback credentials are not configured.",
            )
        return OCRError(
            "ocr_engine_unavailable",
            f"No text recogniser is installed for '{language}'. Install EasyOCR or Tesseract.",
        )
    if code == "ocr_timeout":
        return OCRError("ocr_timeout", "Text recognition timed out. Keep the page steady and try again.")
    if code.startswith("unsupported_language"):
        return OCRError("unsupported_language", f"Language '{language}' is not enabled for OCR.")
    if code.startswith("invalid_image"):
        return OCRError("invalid_image", "Captured image could not be decoded for OCR.")
    return OCRError("ocr_failed", "Local text recognition failed. Keep the book still and try again.")


def detect_language(image, default):
    """Which of English, Malayalam or Hindi is mostly on the page."""
    cmd = resolve_tesseract_cmd(settings.TESSERACT_CMD)
    if image.shape[1] > 960:  # telling the scripts apart does not need full size
        image = cv2.resize(image, None, fx=960 / image.shape[1], fy=960 / image.shape[1],
                           interpolation=cv2.INTER_AREA)
    good, png = cv2.imencode(".png", image)
    if not cmd or not good:
        return default
    args = [cmd, "stdin", "stdout", "-l", "eng+mal+hin", "--psm", "3"]
    data_dir = resolve_tessdata_dir()
    if data_dir:
        args += ["--tessdata-dir", data_dir]
    try:
        run = subprocess.run(args, input=png.tobytes(), capture_output=True, timeout=settings.OCR_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return default
    text = run.stdout.decode("utf-8", errors="replace")
    counts = {"en": sum(c.isascii() and c.isalpha() for c in text),
              "ml": sum("\u0d00" <= c <= "\u0d7f" for c in text),
              "hi": sum("\u0900" <= c <= "\u097f" for c in text)}
    # Indic textbooks often include ASCII option markers like (a), (b), (c).
    if counts["ml"] >= 10 and "ml" in settings.OCR_LANGUAGES and counts["ml"] >= counts["hi"]:
        return "ml"
    if counts["hi"] >= 10 and "hi" in settings.OCR_LANGUAGES:
        return "hi"
    best = max(counts, key=counts.get)
    return best if counts[best] >= 10 and best in settings.OCR_LANGUAGES else default


def hybrid_ocr(image, language):
    """Run Hybrid OCR and return standardized result dict (text='' when nothing readable found)."""
    r = get_hybrid_ocr().extract_text(image, language)
    engine = r.get("engine") or "hybrid"
    base = {
        "language": language,
        "confidence": r.get("confidence"),
        "engine": engine,
        "provider": engine,
        "fallback_used": r.get("fallback_used", False),
    }
    if r["success"]:
        return {**base, "text": r["text"]}
    error = r.get("error") or ""
    if error in ("no_text_found", "low_confidence"):
        log.info("Hybrid OCR returned %s for %s (diagnostics=%s)", error, language, r.get("diagnostics"))
        return {**base, "text": ""}
    log.warning("Hybrid OCR failed for %s: %s (diagnostics=%s)", language, error, r.get("diagnostics"))
    raise _map_ocr_error(error, language, r.get("cloud_status"))


def ocr_text(image, language):
    """Returns {"text", "language", "confidence", "provider", "engine"}. Text is "" when none was found."""
    r = _get_ocr().extract_text(image, language)
    engine = r["engine"] or "local"
    base = {"language": language, "confidence": r["confidence"], "provider": engine, "engine": engine}
    if r["success"]:
        return {**base, "text": r["text"]}
    if r["error"] in ("no_text_found", "low_confidence"):
        return {**base, "text": ""}
    log.warning("Local OCR failed for %s: %s", language, r["error"])
    if (r["error"] or "").startswith("no_engine_installed_for"):
        raise speech.SpeechError(
            "No text recogniser is installed for this language. See the README (Tesseract data packs).")
    raise speech.SpeechError("Local text recognition failed. Keep the book still and try again.")


def speak(text, language, speed, voice_id=None):
    """Returns (bytes, content_type, seconds, provider, voice_id). Never changes language."""
    tts_dir = settings.MEDIA_ROOT / "tts_tmp"
    cleanup_audio(tts_dir)
    r = _get_tts().generate_audio(text, language, speed, voice_id)
    if not r["success"]:
        log.warning("Local TTS failed for %s: %s", language, r["error"])
        raise speech.SpeechError("No local voice is working for this language right now.")
    path = Path(r["audio_path"])
    try:
        data = path.read_bytes()
    finally:
        path.unlink(missing_ok=True)  # we own the temporary file
    kind = "audio/wav" if path.suffix.lower() == ".wav" else "audio/mpeg"
    return data, kind, max(1.0, len(text) / (14 * speed)), r["provider"], r["voice_id"]


def voices(language=None):
    """Voice catalogue in the same shape the rest of the app expects."""
    return _get_tts().list_available_voices(language)
