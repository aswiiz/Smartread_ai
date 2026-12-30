from unittest import mock

from django.test import SimpleTestCase

from app.services.ai import gemini

ON = {"GEMINI_ENABLED": "True", "GEMINI_API_KEY": "test", "GEMINI_MAX_RETRIES": "0"}
TEXT = "Computr Engineering uses a CPU in 2026."


def answer(*pairs):
    return {"corrections": [{"wrong": w, "right": r, "sure": True} for w, r in pairs],
            "abbreviations": [{"word": "CPU", "say": "C P U"}]}


@mock.patch.dict("os.environ", ON)
class GeminiTests(SimpleTestCase):
    def setUp(self):
        gemini._cache.clear()

    def test_fixes_word_and_caches(self):
        with mock.patch.object(gemini, "request", return_value=answer(("Computr", "Computer"))) as call:
            out = gemini.improve(TEXT, "en", 0.5)
            gemini.improve(TEXT, "en", 0.5)
        self.assertEqual(out["text"], "Computer Engineering uses a CPU in 2026.")
        self.assertIn("C P U", out["speech_text"])
        self.assertEqual(out["original_text"], TEXT)
        self.assertEqual(call.call_count, 1)

    def test_rejects_invented_text_and_number_changes(self):
        bad = answer(("Engineering", "Engineering is fun"), ("2026", "2025"), ("uses", "destroys"))
        with mock.patch.object(gemini, "request", return_value=bad):
            self.assertEqual(gemini.improve(TEXT, "en", 0.5)["text"], TEXT)

    def test_keeps_malayalam_and_hindi_marks(self):
        for text, wrong, right in (("ഈ സക്മേളനമാണ്‌.", "സക്മേളനമാണ്‌", "സമ്മേളനമാണ്‌"),
                                   ("यह विदयालय है।", "विदयालय", "विद्यालय")):
            with mock.patch.object(gemini, "request", return_value=answer((wrong, right))):
                self.assertIn(right, gemini.improve(text, "ml", 0.5)["text"])

    def test_failure_keeps_ocr_text(self):
        with mock.patch.object(gemini, "request", side_effect=TimeoutError):
            out = gemini.improve(TEXT, "en", 0.5)
        self.assertEqual((out["text"], out["ai"]), (TEXT, "unavailable"))

    def test_off_or_clean_text_makes_no_request(self):
        with mock.patch.object(gemini, "request") as call:
            gemini.improve("A clean line.", "en", 0.97)
            with mock.patch.dict("os.environ", {"GEMINI_ENABLED": "False"}):
                gemini.improve(TEXT, "en", 0.1)
        call.assert_not_called()
