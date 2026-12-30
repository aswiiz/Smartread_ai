import time
from pathlib import Path
from .adapters import EdgeTTSAdapter, CoquiTTSAdapter
from .audio_generator import prepare_text, chunk, new_path, validate_audio, concatenate

LANGUAGES = ("en", "ml", "hi")
# Candidates only; each is checked against the live catalogue before use.
CANDIDATES = {
    "en": ["en-IN-NeerjaNeural", "en-IN-PrabhatNeural", "tts_models/en/ljspeech/vits"],
    "ml": ["ml-IN-SobhanaNeural", "ml-IN-MidhunNeural", "tts_models/mal/fairseq/vits"],
    "hi": ["hi-IN-SwaraNeural", "hi-IN-MadhurNeural", "tts_models/hin/fairseq/vits"],
}
TEST_TEXT = {"en": "The water cycle has four main stages.",
             "ml": "ജലചക്രത്തിന് നാല് പ്രധാന ഘട്ടങ്ങളുണ്ട്.",
             "hi": "जल चक्र के चार मुख्य चरण होते हैं।"}

class TTSService:
    def __init__(self, output_dir="media/temporary", adapters=None, candidates=None, retries=1):
        self.output_dir, self.retries = output_dir, retries
        self.adapters = adapters if adapters is not None else [EdgeTTSAdapter(), CoquiTTSAdapter()]
        self.candidates = candidates or CANDIDATES
        self.verified, self.errors = set(), {}

    def _voices(self, language):
        found = {}
        for a in self.adapters:
            try:
                for v in a.list_voices():
                    if v["language"] == language:
                        found[v["voice_id"]] = (a, v)
            except Exception as e:
                self.errors[a.name] = f"catalogue: {e!r}"
        return found

    def list_available_voices(self, language=None):
        out = []
        for l in ([language] if language else LANGUAGES):
            for vid, (a, v) in self._voices(l).items():
                out.append({**v, "provider": a.name, "requires_internet": a.requires_internet,
                            "offline_available": not a.requires_internet,
                            "verified": vid in self.verified})
        return out

    def _render(self, adapter, chunks, language, voice_id, speed):
        target, parts = new_path(self.output_dir, adapter.extension), []
        try:
            for piece in chunks:
                part = new_path(self.output_dir, adapter.extension)
                parts.append(part)
                for attempt in range(self.retries + 1):
                    try:
                        adapter.generate(piece, language, voice_id, speed, part)
                        validate_audio(part)
                        break
                    except Exception:
                        if attempt == self.retries: raise
                        time.sleep(0.5)
            concatenate(parts, target)
            return target
        except Exception:
            target.unlink(missing_ok=True)
            raise
        finally:
            for p in parts: p.unlink(missing_ok=True)

    def verify(self, language, voice_id):
        r = self.generate_audio(TEST_TEXT.get(language, ""), language, voice_id=voice_id, _fallback=False)
        if r["success"]:
            Path(r["audio_path"]).unlink(missing_ok=True)
        return r

    def generate_audio(self, text, language="en", speed=1.0, voice_id=None, _fallback=True):
        def fail(error):
            return {"success": False, "audio_path": None, "language": language,
                    "provider": None, "voice_id": voice_id, "error": error}
        if language not in LANGUAGES:
            return fail(f"unsupported_language: {language}")
        if not isinstance(text, str) or not prepare_text(text):
            return fail("empty_text")
        if not isinstance(speed, (int, float)) or not 0.5 <= speed <= 2.0:
            return fail("speed must be between 0.5 and 2.0")
        voices = self._voices(language)
        if voice_id and voice_id not in voices:
            return fail(f"voice_not_available_for_{language}: {voice_id}")
        configured = [v for v in self.candidates.get(language, []) if v in voices]
        order = [voice_id] if voice_id else configured[:1]
        if not order:
            return fail(f"no_voice_configured_or_available: {language} {self.errors or ''}".strip())
        if _fallback:  # verified voices of the SAME language only
            order += [v for v in voices if v in self.verified and v not in order]
            if not any(v in self.verified for v in order[1:]):
                for alt in configured:
                    if alt not in order: order.append(alt)
        chunks, errors = chunk(prepare_text(text)), []
        for i, vid in enumerate(order):
            adapter = voices[vid][0]
            if i and vid not in self.verified and not self.verify(language, vid)["success"]:
                continue
            try:
                path = self._render(adapter, chunks, language, vid, speed)
            except Exception as e:
                errors.append(f"{vid}: {e!r}")
                self.verified.discard(vid)
                continue
            self.verified.add(vid)
            return {"success": True, "audio_path": str(path), "language": language,
                    "provider": adapter.name, "voice_id": vid, "error": None}
        return fail("; ".join(errors))
