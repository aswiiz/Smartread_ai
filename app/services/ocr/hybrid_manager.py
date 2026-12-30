"""Centralized Hybrid OCR Manager (no Django imports, testable standalone).

Routing policy:
- English ('en'): EasyOCR primary -> Tesseract fallback -> optional Cloud fallback
- Hindi   ('hi'): EasyOCR primary -> Tesseract fallback -> optional Cloud fallback
- Malayalam ('ml'): Tesseract primary -> optional Cloud fallback
"""
import concurrent.futures
import logging
from threading import Lock

from app.services.vision.preprocessing import preprocess, rotate_image, deskew
from .base import load_image
from .easyocr_engine import EasyOCREngine
from .language_support import (
    LANGUAGES,
    TESSERACT,
    easyocr_installed,
    verify_traineddata,
)
from .normalization import normalize
from .tesseract_engine import TesseractEngine

log = logging.getLogger(__name__)

DEFAULT_ROUTING = {
    "en": ("easyocr", "tesseract"),
    "hi": ("easyocr", "tesseract"),
    "ml": ("tesseract",),
}


class HybridOCRManager:
    def __init__(
        self,
        *,
        easyocr_enabled=True,
        tesseract_enabled=True,
        cloud_ocr_enabled=False,
        cloud_ocr_fallback=True,
        cloud_ocr_fn=None,
        cloud_configured=False,
        confidence_threshold=0.60,
        tesseract_cmd=None,
        ocr_timeout=60,
        allowed_languages=LANGUAGES,
        easyocr_download=False,
        routing=None,
        engines=None,
        preprocess_enabled=True,
        adaptive_threshold_retry=True,
        orientation_correction=False,
    ):
        self.easyocr_enabled = bool(easyocr_enabled)
        self.tesseract_enabled = bool(tesseract_enabled)
        self.cloud_ocr_enabled = bool(cloud_ocr_enabled)
        self.cloud_ocr_fallback = bool(cloud_ocr_fallback)
        self.cloud_ocr_fn = cloud_ocr_fn
        self.cloud_configured = bool(cloud_configured)
        self.confidence_threshold = float(confidence_threshold)
        self.tesseract_cmd = tesseract_cmd
        self.ocr_timeout = max(1, int(ocr_timeout))
        self.allowed_languages = tuple(
            lang for lang in (allowed_languages or LANGUAGES) if lang in LANGUAGES
        )
        self.easyocr_download = bool(easyocr_download)
        self.routing = dict(DEFAULT_ROUTING if routing is None else routing)
        self.preprocess_enabled = bool(preprocess_enabled)
        self.adaptive_threshold_retry = bool(adaptive_threshold_retry)
        self.orientation_correction = bool(orientation_correction)

        self._lock = Lock()
        self._pool = concurrent.futures.ThreadPoolExecutor(max_workers=2)
        if engines is not None:
            self._engines = dict(engines)
        else:
            self._engines = {
                "easyocr": EasyOCREngine(
                    gpu=False,
                    download=self.easyocr_download,
                    enabled=self.easyocr_enabled,
                ),
                "tesseract": TesseractEngine(
                    timeout=self.ocr_timeout,
                    cmd=self.tesseract_cmd,
                    enabled=self.tesseract_enabled,
                ),
            }

    def close(self):
        with self._lock:
            for eng in self._engines.values():
                close_fn = getattr(eng, "close", None)
                if callable(close_fn):
                    close_fn()
            self._pool.shutdown(wait=False, cancel_futures=True)

    def _run_with_timeout(self, fn, *args, timeout=None):
        deadline = self.ocr_timeout if timeout is None else timeout
        future = self._pool.submit(fn, *args)
        try:
            return future.result(timeout=deadline)
        except concurrent.futures.TimeoutError as exc:
            future.cancel()
            raise TimeoutError("ocr_timeout") from exc

    def _prepare(self, img, *, adaptive=False):
        if not self.preprocess_enabled:
            return img
        out = preprocess(
            img,
            denoise=True,
            enhance=True,
            correct_perspective=True,
            adaptive_threshold=adaptive,
        )
        if self.orientation_correction:
            tess = self._engines.get("tesseract")
            detect_fn = getattr(tess, "detect_orientation", None)
            if callable(detect_fn):
                try:
                    angle = detect_fn(out)
                    if angle in (90, 180, 270):
                        out = rotate_image(out, angle)
                except Exception as exc:
                    log.debug("Orientation correction skipped: %s", type(exc).__name__)
        return deskew(out)

    def _result(
        self,
        success,
        *,
        text="",
        language="en",
        confidence=None,
        engine=None,
        error=None,
        fallback_used=False,
        cloud_status=None,
        diagnostics=None,
    ):
        return {
            "success": bool(success),
            "text": text,
            "language": language,
            "confidence": None if confidence is None else round(float(confidence), 4),
            "engine": engine,
            "provider": engine,
            "fallback_used": bool(fallback_used),
            "cloud_status": cloud_status,
            "error": error,
            "diagnostics": list(diagnostics or []),
        }

    def _engine_unavailable_reason(self, name, language):
        eng = self._engines.get(name)
        if eng is None:
            return f"{name}: not_registered"
        if hasattr(eng, "enabled") and not eng.enabled:
            return f"{name}: disabled"
        if name == "tesseract":
            exe_fn = getattr(eng, "executable", None)
            if callable(exe_fn) and exe_fn() is None:
                return "tesseract: executable_not_found"
            code = TESSERACT.get(language)
            if code and not eng.supports(language):
                return f"tesseract: language_model_missing ({code}.traineddata)"
        elif name == "easyocr":
            avail_fn = getattr(eng, "is_available", None)
            if callable(avail_fn) and not avail_fn():
                return "easyocr: package_not_installed"
        if not eng.supports(language):
            return f"{name}: unsupported_for_{language}"
        return None

    def _try_cloud(self, raw_img, language, diagnostics):
        if not (self.cloud_ocr_enabled or self.cloud_ocr_fallback):
            return None, "disabled"
        if self.cloud_ocr_fn is None or not self.cloud_configured:
            diagnostics.append("cloud: credentials_not_configured")
            return None, "unavailable_no_credentials"
        try:
            res = self._run_with_timeout(self.cloud_ocr_fn, raw_img, language, timeout=self.ocr_timeout)
        except TimeoutError:
            diagnostics.append("cloud: timeout")
            return None, "timeout"
        except Exception as exc:
            log.warning("Cloud OCR fallback failed: %s: %s", type(exc).__name__, exc)
            diagnostics.append(f"cloud: failed ({type(exc).__name__})")
            return None, "failed"
        if not isinstance(res, dict):
            diagnostics.append("cloud: invalid_response")
            return None, "invalid_response"
        text = normalize(res.get("text", ""))
        if not text:
            diagnostics.append("cloud: no_text_found")
            return None, "no_text_found"
        return (
            {
                "text": text,
                "confidence": res.get("confidence"),
                "engine": res.get("provider") or res.get("engine") or "cloud",
            },
            "used",
        )

    def _passes_threshold(self, confidence):
        if confidence is None:
            return True
        return float(confidence) >= self.confidence_threshold

    def _is_valid_text(self, text, language):
        """Reject empty, symbol-only, or short fragment garbage (e.g., '(a) (C) Bs 9:1')."""
        if not text or not text.strip():
            return False
        if language == "ml":
            chars = [c for c in text if "\u0d00" <= c <= "\u0d7f"]
            return len(chars) >= 12
        if language == "hi":
            chars = [c for c in text if "\u0900" <= c <= "\u097f"]
            return len(chars) >= 12
        # English: require at least 15 ASCII letters and 3+ words of length >= 2
        letters = [c for c in text if c.isascii() and c.isalpha()]
        if len(letters) < 15:
            return False
        words = [w for w in text.split() if sum(c.isascii() and c.isalpha() for c in w) >= 2]
        return len(words) >= 3

    def extract_text(self, image, language="en"):
        diagnostics = []
        if language not in self.allowed_languages:
            return self._result(
                False,
                language=language,
                error=f"unsupported_language: {language}",
                diagnostics=[f"allowed_languages={list(self.allowed_languages)}"],
            )
        try:
            raw_img = load_image(image)
        except (ValueError, OSError) as exc:
            return self._result(
                False,
                language=language,
                error=f"invalid_image: {exc}",
            )

        route = tuple(self.routing.get(language, ()))
        best = None  # (confidence_sort_key, text, confidence, engine_name)
        any_engine_ran = False
        had_timeout = False
        had_failure = False
        missing_model = False

        for idx, name in enumerate(route):
            eng = self._engines.get(name)
            reason = self._engine_unavailable_reason(name, language)
            if reason is not None:
                diagnostics.append(reason)
                if "language_model_missing" in reason:
                    missing_model = True
                continue
            any_engine_ran = True
            if name == "tesseract" and language in ("ml", "hi"):
                # Malayalam/Hindi vowel signs & chillus are damaged by adaptive thresholding and heavy denoising.
                attempts = [raw_img, deskew(preprocess(raw_img))]
                if self.preprocess_enabled:
                    attempts.append(deskew(preprocess(raw_img, enhance=True)))
            else:
                prepared = self._prepare(raw_img, adaptive=False)
                attempts = [prepared]
                if name == "tesseract" and self.preprocess_enabled and self.adaptive_threshold_retry:
                    attempts.append(self._prepare(raw_img, adaptive=True))
                    attempts.append(raw_img)  # filtering sometimes erases thin webcam text
            for pass_no, candidate_img in enumerate(attempts):
                try:
                    raw_text, conf = self._run_with_timeout(eng.recognize, candidate_img, language)
                except TimeoutError:
                    had_timeout = True
                    diagnostics.append(f"{name}: timeout")
                    break
                except Exception as exc:
                    had_failure = True
                    log.warning("Local OCR %s failed for %s: %s: %s", name, language, type(exc).__name__, exc)
                    diagnostics.append(f"{name}: failed ({type(exc).__name__})")
                    break
                text = normalize(raw_text)
                if not text:
                    diagnostics.append(f"{name}[pass{pass_no + 1}]: no_text_found")
                    continue
                if not self._is_valid_text(text, language):
                    diagnostics.append(f"{name}[pass{pass_no + 1}]: rejected_invalid_fragments")
                    continue
                score = 0.0 if conf is None else float(conf)
                if best is None or score > best[0]:
                    best = (score, text, conf, name)
                if self._passes_threshold(conf):
                    return self._result(
                        True,
                        text=text,
                        language=language,
                        confidence=conf,
                        engine=name,
                        fallback_used=(idx > 0),
                        cloud_status="not_needed",
                        diagnostics=diagnostics,
                    )
                diagnostics.append(
                    f"{name}[pass{pass_no + 1}]: low_confidence ({score:.2f} < {self.confidence_threshold:.2f})"
                )

        cloud_result, cloud_status = self._try_cloud(raw_img, language, diagnostics)
        if cloud_result is not None:
            return self._result(
                True,
                text=cloud_result["text"],
                language=language,
                confidence=cloud_result["confidence"],
                engine=cloud_result["engine"],
                fallback_used=True,
                cloud_status=cloud_status,
                diagnostics=diagnostics,
            )

        if best is not None:
            _, text, conf, eng_name = best
            return self._result(
                False,
                text=text,
                language=language,
                confidence=conf,
                engine=eng_name,
                error="low_confidence",
                fallback_used=False,
                cloud_status=cloud_status,
                diagnostics=diagnostics,
            )

        if not any_engine_ran:
            if cloud_status == "unavailable_no_credentials" and (self.cloud_ocr_enabled or self.cloud_ocr_fallback):
                error = (
                    f"language_model_missing: {language}"
                    if missing_model
                    else f"no_engine_installed_for: {language}"
                )
                diagnostics.append("cloud_fallback_unavailable")
            elif missing_model:
                error = f"language_model_missing: {language}"
            else:
                error = f"no_engine_installed_for: {language}"
        elif had_timeout:
            error = "ocr_timeout"
        elif had_failure:
            error = "ocr_failed"
        else:
            error = "no_text_found"

        return self._result(
            False,
            language=language,
            error=error,
            fallback_used=False,
            cloud_status=cloud_status,
            diagnostics=diagnostics,
        )

    def diagnostics(self):
        tess_info = verify_traineddata(self.tesseract_cmd)
        easy_pkg = easyocr_installed()
        per_lang = {}
        for lang in self.allowed_languages:
            available = []
            for name in self.routing.get(lang, ()):
                if self._engine_unavailable_reason(name, lang) is None:
                    available.append(name)
            per_lang[lang] = {
                "route": list(self.routing.get(lang, ())),
                "available_local": available,
                "cloud_fallback": bool(self.cloud_ocr_fallback and self.cloud_configured),
            }
        return {
            "easyocr": {
                "enabled": self.easyocr_enabled,
                "installed": easy_pkg,
            },
            "tesseract": {
                "enabled": self.tesseract_enabled,
                "executable": tess_info["executable"],
                "available": tess_info["available"],
                "traineddata": tess_info["traineddata"],
                "error": tess_info["error"],
            },
            "cloud": {
                "enabled": self.cloud_ocr_enabled,
                "fallback": self.cloud_ocr_fallback,
                "configured": self.cloud_configured,
            },
            "confidence_threshold": self.confidence_threshold,
            "timeout_seconds": self.ocr_timeout,
            "languages": per_lang,
        }
