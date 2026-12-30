from .base import load_image
from .easyocr_engine import EasyOCREngine
from .language_support import LANGUAGES, availability
from .normalization import normalize
from .tesseract_engine import TesseractEngine

class OCRService:
    def __init__(self, engines=None, min_confidence=0.30):
        self.engines = engines if engines is not None else [EasyOCREngine(), TesseractEngine()]
        self.min_confidence = min_confidence

    def extract_text(self, image, language="en"):
        def result(ok, text="", conf=None, engine=None, error=None):
            return {"success": ok, "text": text, "language": language,
                    "confidence": conf, "engine": engine, "error": error}
        if language not in LANGUAGES:
            return result(False, error=f"unsupported_language: {language}")
        try:
            img = load_image(image)
        except (ValueError, OSError) as e:
            return result(False, error=f"invalid_image: {e}")
        errors = []
        for eng in self.engines:
            if not eng.supports(language):
                continue
            try:
                text, conf = eng.recognize(img, language)
            except Exception as e:  # missing model files, timeouts, engine faults
                errors.append(f"{eng.name}: {e}")
                continue
            text = normalize(text)
            if not text:
                return result(False, engine=eng.name, error="no_text_found")
            if conf is not None and conf < self.min_confidence:
                return result(False, text, conf, eng.name, "low_confidence")
            return result(True, text, conf, eng.name)
        return result(False, error="; ".join(errors) or f"no_engine_installed_for: {language}")

    def availability(self):
        return availability()
