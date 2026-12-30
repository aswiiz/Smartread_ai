"""The hands-free desktop reader, with a fake camera, OCR and voices."""
from unittest import mock

from django.test import SimpleTestCase

import reader
from app.reader.tests import PAGE_A


class Camera:
    frame, state = PAGE_A, "connected"

    def get_frame(self):
        return self.frame, 1

    def status(self):
        return {"state": self.state}


class DesktopReaderTests(SimpleTestCase):
    def setUp(self):
        self.said, self.played, self.now = [], [], 0.0
        self.offline_ok = True
        self.camera = Camera()
        for target, value in (
                (mock.patch.object(reader, "quick_ocr", return_value=("The water cycle has stages.", 0.9)), None),
                (mock.patch.object(reader.local_ai, "detect_language", return_value="en"), None),
                (mock.patch.object(reader.adapters, "extract_text",
                                   return_value={"text": "The water cycle."}), None),
                (mock.patch.object(reader.adapters, "generate_audio",
                                   return_value=(b"x", "audio/mpeg", 1, "edge", "v")), None)):
            target.start()
            self.addCleanup(target.stop)
        reader.local_ai.history.clear(reader.USER)
        env = mock.patch.dict("os.environ", {"FIRST_LANGUAGE": "en"})
        env.start()
        self.addCleanup(env.stop)
        self.reader = reader.Reader(self.camera, say=self.say, player=lambda *a: self.played.append(a),
                                    clock=lambda: self.now)
        self.reader.tracker.vision.config.stable_seconds = 0

    def say(self, text, language="en"):
        self.said.append(text)
        return self.offline_ok

    def test_reads_a_still_page_once(self):
        self.assertEqual(self.reader.step(), "read")
        for _ in range(3):
            self.reader.step()
        self.assertEqual(len(self.played), 1)

    def test_uses_computer_voice_without_internet(self):
        reader.adapters.generate_audio.side_effect = OSError("offline")
        self.assertEqual(self.reader.step(), "read")
        self.assertIn("The water cycle has stages.", self.said)

    def test_page_is_offered_again_when_no_voice_worked(self):
        reader.adapters.generate_audio.side_effect = OSError("offline")
        self.offline_ok = False
        self.assertEqual(self.reader.step(), "no_voice")
        self.offline_ok = True
        self.assertEqual(self.reader.step(), "read")

    def test_missing_camera_is_spoken_but_not_repeated(self):
        self.camera.frame, self.camera.state = None, "reconnecting"
        self.reader.step()
        self.reader.step()
        self.assertEqual(len(self.said), 1)


class SpeechPartTests(SimpleTestCase):
    def test_lines_are_joined_and_split_at_sentences(self):
        self.assertEqual(reader.speech_parts("One two\nthree. Four.", limit=12),
                         ["One two three.", "Four."])
