import cv2
import numpy as np
from django.conf import settings
from django.core.management.base import BaseCommand

from app.reader import local_ai, providers, speech

SAMPLES = {"en": "Welcome to Smart Read.", "ml": "നമസ്കാരം.", "hi": "नमस्ते।"}


class Command(BaseCommand):
    help = "Test each configured AI service with one small real request (may use credits)."

    def add_arguments(self, parser):
        parser.add_argument("--language", default="ml", choices=list(SAMPLES))
        parser.add_argument("--image", help="photo of a page to OCR")

    def handle(self, *args, language, image, **options):
        diag = local_ai.get_hybrid_ocr().diagnostics()
        self.stdout.write(
            f"Hybrid OCR: mode={settings.AI_MODE}, threshold={diag['confidence_threshold']}, "
            f"easyocr(enabled={diag['easyocr']['enabled']}, installed={diag['easyocr']['installed']}), "
            f"tesseract(enabled={diag['tesseract']['enabled']}, exe={diag['tesseract']['executable']}, "
            f"traineddata={diag['tesseract']['traineddata']}), "
            f"cloud(enabled={diag['cloud']['enabled']}, fallback={diag['cloud']['fallback']}, "
            f"configured={diag['cloud']['configured']})"
        )
        for lang_code, info in diag["languages"].items():
            self.stdout.write(
                f"  Route {lang_code}: order={info['route']}, "
                f"available_local={info['available_local']}, cloud_fallback={info['cloud_fallback']}"
            )
        frame = cv2.imread(image) if image else None
        if frame is None:
            frame = np.full((200, 800, 3), 255, np.uint8)
            cv2.putText(frame, "Hello Smart Read", (40, 120), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 0, 0), 3)
        jpg = cv2.imencode(".jpg", frame)[1].tobytes()
        for name in settings.OCR_PROVIDERS:
            if not settings.AI_KEYS.get(name):
                self.stdout.write(f"OCR {name}: skipped (no key)")
                continue
            try:
                result = providers.cloud_ocr(jpg, language if image else "en", [name],
                                             settings.AI_KEYS, settings.AI_MODELS, settings.AI_TIMEOUT)
                self.stdout.write(f"OCR {name}: OK {result['text'][:80]!r}")
            except Exception as exc:
                self.stdout.write(f"OCR {name}: FAILED {exc}")
        engines = {"indic": speech._indic, "edge-tts": speech._edge_engine, "sarvam": speech._sarvam}
        for name in settings.TTS_PROVIDERS:
            try:
                data, _, seconds, voice = engines[name](SAMPLES[language], language, 1.0)
                out = settings.BASE_DIR / f"check_{name}.{'mp3' if name == 'edge-tts' else 'wav'}"
                out.write_bytes(data)
                self.stdout.write(f"TTS {name}: OK {voice}, {seconds:.1f}s, listen to {out.name}")
            except Exception as exc:
                self.stdout.write(f"TTS {name}: FAILED {type(exc).__name__}: {exc}")
