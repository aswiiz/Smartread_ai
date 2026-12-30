"""Offline voices via Coqui TTS (maintained fork: pip install coqui-tts)."""
from importlib.util import find_spec
from pathlib import Path
from threading import Lock
from ..base import TTSAdapter

MODELS = {  # model name -> language. Fairseq (MMS) weights are CC-BY-NC 4.0.
    "tts_models/en/ljspeech/vits": "en",       # US English; needs system espeak-ng
    "tts_models/hin/fairseq/vits": "hi",
    "tts_models/mal/fairseq/vits": "ml",
}

class CoquiTTSAdapter(TTSAdapter):
    name, extension, requires_internet = "coqui", "wav", False

    def __init__(self, gpu=False):
        self.gpu, self._models, self._lock = gpu, {}, Lock()

    def is_available(self):
        return find_spec("TTS") is not None

    def _downloaded(self, model):
        from trainer.io import get_user_data_dir
        folder = Path(get_user_data_dir("tts")) / model.replace("/", "--")
        return folder.is_dir() and any(folder.glob("*.pth"))

    def list_voices(self):
        if not self.is_available():
            return []
        return [{"voice_id": m, "language": l, "locale": "en-US" if l == "en" else f"{l}-IN",
                 "display_name": f"Coqui {l} (offline)"}
                for m, l in MODELS.items() if self._downloaded(m)]  # never downloads at runtime

    def generate(self, text, language, voice_id, speed, output_path):
        from TTS.api import TTS
        if MODELS.get(voice_id) != language:
            raise ValueError("voice does not match language")
        with self._lock:
            if voice_id not in self._models:
                tts = TTS(voice_id, progress_bar=False).to("cuda" if self.gpu else "cpu")
                model = tts.synthesizer.tts_model
                self._models[voice_id] = (tts, getattr(model, "length_scale", None))
            tts, base = self._models[voice_id]
            if base is not None:
                tts.synthesizer.tts_model.length_scale = base / speed
            elif speed != 1.0:
                raise RuntimeError("model does not support speed control")
            tts.tts_to_file(text=text, file_path=str(output_path))
