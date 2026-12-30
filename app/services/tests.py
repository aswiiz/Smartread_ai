import sys, tempfile, types, unittest, wave
from unittest import mock
from pathlib import Path
import cv2, numpy as np
root = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(root), str(root / "scripts")]
from make_samples import page, PAGES
from app.services.ocr import OCRService
from app.services.ocr.language_support import availability
from app.services.reading import PageHistory, PageTransitionDetector
from app.services.speech import TTSService
from app.services.speech.adapters import CoquiTTSAdapter
from app.services.speech.audio_generator import chunk
from app.services.speech.base import TTSAdapter
from app.services.vision import VisionService

A, B = page(PAGES["page1"]), page(PAGES["page2"])

class Fake(TTSAdapter):
    name, extension = "fake", "wav"
    def __init__(self, fail=()): self.fail = fail
    def list_voices(self):
        return [{"voice_id": i, "language": l, "locale": l, "display_name": i}
                for i, l in (("en1", "en"), ("ml1", "ml"), ("ml2", "ml"), ("hi1", "hi"))]
    def generate(self, text, language, voice_id, speed, output_path):
        if voice_id in self.fail: raise RuntimeError("down")
        with wave.open(str(output_path), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(b"\0" * 400)

class Vision(unittest.TestCase):
    def test_blur(self):
        v = VisionService()
        self.assertTrue(v.check_blur(A)["is_sharp"])
        self.assertFalse(v.check_blur(cv2.GaussianBlur(A, (21, 21), 0))["is_sharp"])
    def test_light(self):
        v = VisionService()
        self.assertEqual(v.check_brightness(np.full((50, 50), 10, np.uint8))["status"], "too_dark")
        self.assertEqual(v.check_brightness(np.full((50, 50), 250, np.uint8))["status"], "too_bright")
        self.assertTrue(v.check_brightness(A)["acceptable"])
    def test_motion_and_stability(self):
        v = VisionService()
        v.detect_motion(A)
        self.assertFalse(v.detect_motion(A)["motion"])
        self.assertTrue(v.detect_motion(B)["motion"])
        self.assertFalse(v.is_page_stable(A, 0)["stable"])
        for t in (1, 2): v.is_page_stable(A, t)
        self.assertTrue(v.is_page_stable(A, 3)["stable"])
        self.assertFalse(v.is_page_stable(B, 3.5)["stable"])
    def test_invalid(self):
        with self.assertRaises(ValueError): VisionService().check_blur(None)

class Reading(unittest.TestCase):
    def feed(self, d, frame, start):
        return [d.observe(frame, start + i) for i in range(4)]
    def test_transitions(self):
        d = PageTransitionDetector()
        self.assertEqual(self.feed(d, A, 0)[-1], "candidate")
        self.assertTrue(d.submit(A, " ".join(PAGES["page1"]))["accepted"])
        self.assertEqual(d.observe(A, 4), "idle")
        d.observe(np.roll(A, 60, 1), 5)                       # hand/adjustment
        self.assertEqual(self.feed(d, A, 6)[-1], "unchanged")  # returned to same page
        self.assertEqual(self.feed(d, B, 10)[-1], "candidate")
        self.assertTrue(d.submit(B, " ".join(PAGES["page2"]))["accepted"])
    def test_duplicates_and_history(self):
        h, t = PageHistory(), " ".join(PAGES["page1"])
        h.check_and_add(A, t)
        h.check_and_add(B, " ".join(PAGES["page2"]))
        self.assertTrue(h.check_and_add(np.roll(A, 40, 1), t.upper() + " ")["duplicate"])
        self.assertFalse(h.check_and_add(A, t, "other-session")["duplicate"])
    def test_similar_text_new_number(self):
        h = PageHistory()
        h.check_and_add(A, "Exercise: answer all the questions below. Page 7")
        self.assertFalse(h.check_and_add(B, "Exercise: answer all the questions below. Page 8")["duplicate"])

class OCR(unittest.TestCase):
    def test_errors(self):
        o = OCRService()
        self.assertIn("unsupported_language", o.extract_text(A, "fr")["error"])
        self.assertIn("invalid_image", o.extract_text(b"junk")["error"])
    @unittest.skipUnless(availability()["en"], "no English OCR engine")
    def test_english(self):
        o = OCRService()
        self.assertIn("water", o.extract_text(A)["text"].lower())
        self.assertEqual(o.extract_text(np.full((200, 200), 255, np.uint8))["error"], "no_text_found")
    def test_missing_languages_report(self):
        for lang, engines in availability().items():
            if not engines:
                self.assertIn("no_engine", OCRService().extract_text(A, lang)["error"])

class Speech(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
    def svc(self, fail=()):
        return TTSService(self.tmp.name, [Fake(fail)], {"en": ["en1"], "ml": ["ml1", "ml2"], "hi": ["hi1"]}, 0)
    def test_success_leaves_one_file(self):
        r = self.svc().generate_audio("Hello. " * 600)
        self.assertTrue(r["success"]); self.assertEqual(len(list(Path(self.tmp.name).iterdir())), 1)
    def test_same_language_fallback(self):
        self.assertEqual(self.svc(("ml1",)).generate_audio("നമസ്കാരം", "ml")["voice_id"], "ml2")
    def test_failure_never_crosses_language(self):
        r = self.svc(("hi1",)).generate_audio("नमस्ते", "hi")
        self.assertFalse(r["success"]); self.assertEqual(list(Path(self.tmp.name).iterdir()), [])
    def test_bad_input(self):
        s = self.svc()
        self.assertFalse(s.generate_audio("")["success"])
        self.assertFalse(s.generate_audio("x", "fr")["success"])
        self.assertFalse(s.generate_audio("x", "en", voice_id="ml1")["success"])
        self.assertFalse(TTSService(self.tmp.name, []).generate_audio("x")["success"])
    def test_chunking_keeps_words(self):
        text = "alpha beta gamma, delta. " * 50
        parts = chunk(text, 40)
        self.assertTrue(all(len(p) <= 40 for p in parts))
        self.assertEqual(" ".join(parts).split(), text.split())

class Adapters(unittest.TestCase):
    """Stand-in modules: checks our wiring, not the real libraries."""
    def test_coqui_speed_and_language(self):
        model = types.SimpleNamespace(length_scale=1.0)
        class TTS:
            def __init__(self, name, progress_bar): self.synthesizer = types.SimpleNamespace(tts_model=model)
            def to(self, device): return self
            def tts_to_file(self, text, file_path): Path(file_path).write_bytes(b"RIFF" + b"0" * 200)
        api = types.SimpleNamespace(TTS=TTS)
        with mock.patch.dict(sys.modules, {"TTS": types.ModuleType("TTS"), "TTS.api": api}), \
                tempfile.TemporaryDirectory() as d:
            a = CoquiTTSAdapter()
            voice = "tts_models/mal/fairseq/vits"
            for _ in range(2): a.generate("x", "ml", voice, 2.0, Path(d) / "a.wav")
            self.assertEqual(model.length_scale, 0.5)  # does not compound
            with self.assertRaises(ValueError): a.generate("x", "hi", voice, 1.0, Path(d) / "b.wav")

    def test_offline_fallback_when_edge_is_down(self):
        class Down(Fake):
            name = "edge-tts"
            def list_voices(self): raise OSError("offline")
        with tempfile.TemporaryDirectory() as d:
            s = TTSService(d, [Down(), Fake()], {"ml": ["edge-ml", "ml1"]}, 0)
            self.assertEqual(s.generate_audio("നമസ്കാരം", "ml")["voice_id"], "ml1")

if __name__ == "__main__":
    unittest.main()
