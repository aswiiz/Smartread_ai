"""The only place that chooses between mock, cloud and local AI work.

Page tracking (stability, blur, duplicates) is the same engine in every mode, so the
reading logic behaves identically whichever OCR or voice service is chosen.
"""
import cv2
from django.conf import settings

from . import local_ai, providers, speech

# Re-exported so the reading loop has one import point.
new_tracker = local_ai.new_tracker
page_quality = local_ai.page_quality
page_visible = local_ai.page_visible


def extract_text(image, language):
    """Returns {"text", "language", "confidence", "provider", "engine"}. Text is "" when nothing was found."""
    mode = settings.AI_MODE
    if mode == "mock":
        return {"text": "[MOCK OCR] This is not text from your page.", "language": language,
                "confidence": None, "provider": "mock", "engine": "mock"}
    if mode == "local":
        return local_ai.ocr_text(image, language)
    if mode == "hybrid":
        return local_ai.hybrid_ocr(image, language)
    h, w = image.shape[:2]
    scale = min(1.0, 2000 / max(h, w))
    if scale < 1:
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    good, jpg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not good:
        raise providers.ProviderError("could not encode image")
    result = providers.cloud_ocr(jpg.tobytes(), language, settings.OCR_PROVIDERS,
                                 settings.AI_KEYS, settings.AI_MODELS, settings.AI_TIMEOUT)
    result.setdefault("engine", result.get("provider"))
    return result


def generate_audio(text, language, speed, voice_id=None):
    """Returns (bytes, content_type, seconds, provider, voice_id)."""
    if settings.AI_MODE == "local":
        return local_ai.speak(text, language, speed, voice_id)
    return speech.synthesize(text, language, speed, voice_id)
