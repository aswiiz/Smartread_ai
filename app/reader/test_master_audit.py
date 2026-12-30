"""Comprehensive unit & integration tests for Gemini, OCR, Layout, Image-to-Text, Performance, and Offline."""
from unittest import mock

import cv2
import numpy as np
from django.test import SimpleTestCase, TestCase

from app.services.ai import gemini
from app.services.ocr import layout_analyzer
from app.services.reading import PageTransitionDetector

ON = {"GEMINI_ENABLED": "True", "GEMINI_API_KEY": "test-key", "GEMINI_MAX_RETRIES": "0"}


@mock.patch.dict("os.environ", ON)
class GeminiAndMultilingualOCRTests(SimpleTestCase):
    def setUp(self):
        gemini._cache.clear()
        gemini._region_cache.clear()

    def test_english_merged_word_and_spelling_fix(self):
        ocr = "Computr Engineering uses a CPU inthe book."
        ans = {
            "corrections": [
                {"wrong": "Computr", "right": "Computer", "sure": True},
                {"wrong": "inthe", "right": "in the", "sure": True},
            ],
            "abbreviations": [{"word": "CPU", "say": "C P U"}],
            "missing_text": False,
        }
        with mock.patch.object(gemini, "request", return_value=ans):
            out = gemini.improve(ocr, "en", 0.6)
        self.assertEqual(out["original_text"], ocr)
        self.assertEqual(out["verified_text"], "Computer Engineering uses a CPU in the book.")
        self.assertIn("C P U", out["speech_text"])
        self.assertEqual(len(out["corrections"]), 2)

    def test_malayalam_and_hindi_unicode_preservation(self):
        ml_ocr = "ഈ സക്മേളനമാണ്‌ പ്രധാനം."
        ml_ans = {"corrections": [{"wrong": "സക്മേളനമാണ്‌", "right": "സമ്മേളനമാണ്‌", "sure": True}]}
        with mock.patch.object(gemini, "request", return_value=ml_ans):
            ml_out = gemini.improve(ml_ocr, "ml", 0.5)
        self.assertEqual(ml_out["verified_text"], "ഈ സമ്മേളനമാണ്‌ പ്രധാനം.")
        self.assertEqual(ml_out["original_text"], ml_ocr)

        hi_ocr = "यह विदयालय सुंदर है।"
        hi_ans = {"corrections": [{"wrong": "विदयालय", "right": "विद्यालय", "sure": True}]}
        with mock.patch.object(gemini, "request", return_value=hi_ans):
            hi_out = gemini.improve(hi_ocr, "hi", 0.5)
        self.assertEqual(hi_out["verified_text"], "यह विद्यालय सुंदर है।")
        self.assertEqual(hi_out["original_text"], hi_ocr)

    def test_hallucination_and_uncertain_words_rejected(self):
        ocr = "The water cycle has stages."
        ans = {
            "corrections": [
                {"wrong": "inventedword", "right": "realword", "sure": True},
                {"wrong": "stages", "right": "phases", "sure": False},
                {"wrong": "water", "right": "fresh clean pure water", "sure": True},
            ],
            "missing_text": True,
        }
        with mock.patch.object(gemini, "request", return_value=ans):
            out = gemini.improve(ocr, "en", 0.5)
        self.assertEqual(out["verified_text"], ocr)
        self.assertEqual(out["corrections"], [])
        self.assertEqual(len(out["uncertain"]), 3)
        self.assertIn("uncertain_corrections_preserved_original", out["warnings"])
        self.assertIn("possible_missing_text", out["warnings"])

    def test_timeout_quota_and_invalid_response_fallback(self):
        class QuotaError(Exception):
            code = 429

        for err in (TimeoutError("timeout"), QuotaError("429"), ValueError("bad json")):
            gemini._cache.clear()
            with mock.patch.object(gemini, "request", side_effect=err):
                out = gemini.improve("Test line.", "en", 0.5)
            self.assertEqual(out["ai"], "unavailable")
            self.assertEqual(out["text"], "Test line.")
            self.assertIn("ai_unavailable", out["warnings"])

    def test_disabled_gemini_makes_no_request(self):
        with mock.patch.dict("os.environ", {"GEMINI_ENABLED": "False"}), \
                mock.patch.object(gemini, "request") as req:
            out = gemini.improve("Test line.", "en", 0.4)
        req.assert_not_called()
        self.assertEqual(out["ai"], "not_used")
        self.assertEqual(out["text"], "Test line.")


class LayoutAnalyzerTests(SimpleTestCase):
    def _box(self, text, left, top, width=120, height=24, conf=0.9):
        return {"text": text, "left": left, "top": top, "width": width, "height": height, "conf": conf}

    def test_multicolumn_reading_order_and_blocks(self):
        boxes = [
            self._box("Chapter One", 100, 30, 220, 40),
            self._box("Left col line 1.", 40, 120, 180, 22),
            self._box("Right col line 1.", 560, 120, 180, 22),
            self._box("Left col line 2.", 40, 160, 180, 22),
            self._box("Right col line 2.", 560, 160, 180, 22),
        ]
        img = np.full((300, 900, 3), 240, np.uint8)
        res = layout_analyzer.analyze(img, "", boxes=boxes, language="en")
        self.assertEqual(res["columns"], 2)
        lines = [b["text"] for b in res["blocks"]]
        self.assertEqual(lines, [
            "Chapter One",
            "Left col line 1.",
            "Left col line 2.",
            "Right col line 1.",
            "Right col line 2.",
        ])
        self.assertEqual(res["blocks"][0]["kind"], "heading")

    def test_spacing_duplicates_and_cutoff_detection(self):
        boxes = [
            self._box("First  line ,here.", 2, 30, 200, 22),
            self._box("Same repeated line.", 50, 70, 200, 22),
            self._box("Same repeated line.", 50, 110, 200, 22),
        ]
        img = np.full((200, 400, 3), 240, np.uint8)
        res = layout_analyzer.analyze(img, "", boxes=boxes, language="en")
        types = {i["type"] for i in res["spacing_issues"]}
        self.assertIn("excessive_spaces", types)
        self.assertIn("punctuation_spacing", types)
        self.assertEqual(len(res["duplicates"]), 1)
        self.assertTrue(res["incomplete_page"])
        self.assertEqual(res["completeness"]["issues"][0]["type"], "cut_off_left")

    def test_image_to_text_blurry_and_gemini_region_verification(self):
        img = np.full((120, 400, 3), 20, np.uint8)  # very dark/shadowed
        boxes = [self._box("dark text", 30, 40, 150, 24, conf=0.45)]
        res = layout_analyzer.analyze(img, "dark text", boxes=boxes, language="en", verify_visual=True)
        self.assertEqual(res["visual_checks"][0]["issue_type"], "blurry_or_shadowed")
        self.assertEqual(res["visual_checks"][0]["recommended_action"], "reposition_or_add_light")

        # Sharp, bright image with suspicious OCR triggers cropped Gemini region check
        bright_img = np.full((120, 400, 3), 240, np.uint8)
        cv2.putText(bright_img, "Hello World", (35, 65), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 20), 2)
        with mock.patch.dict("os.environ", ON), \
                mock.patch.object(gemini, "request_region", return_value={
                    "matches": False, "suggested_text": "Hello World",
                    "issue_type": "wrong_characters", "sure": True, "unreadable": False,
                }):
            gemini._region_cache.clear()
            vis_res = layout_analyzer.analyze(
                bright_img, "Helo Wrld",
                boxes=[self._box("Helo Wrld", 30, 35, 190, 35, conf=0.50)],
                language="en", verify_visual=True,
            )
        self.assertEqual(vis_res["visual_checks"][0]["suggested_text"], "Hello World")
        self.assertEqual(vis_res["visual_checks"][0]["recommended_action"], "apply_verified_fix")


class DuplicateAndCachePerformanceTests(SimpleTestCase):
    def test_duplicate_page_prevention(self):
        tracker = PageTransitionDetector()
        tracker.vision.config.stable_seconds = 0
        img = np.full((240, 320, 3), 235, np.uint8)
        cv2.putText(img, "Page one content", (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (20, 20, 20), 2)
        self.assertTrue(tracker.submit(img, "Page one content", "perf-sess")["accepted"])
        self.assertFalse(tracker.submit(img, "Page one content", "perf-sess")["accepted"])


class MalayalamAndQualityValidationTests(SimpleTestCase):
    def test_rejects_english_fragment_garbage_like_screenshot(self):
        from app.reader import fast
        from app.services.ocr import HybridOCRManager

        garbage = "Bs\n(a)\n(C)\n(MO)\n(a) 1 (b) 6 (c) 1\n9:1"
        self.assertFalse(fast.is_meaningful_ocr(garbage, "en"))
        self.assertFalse(fast.is_good(garbage, 0.90, "en"))
        mgr = HybridOCRManager(easyocr_enabled=False, tesseract_enabled=False, cloud_ocr_fallback=False)
        self.assertFalse(mgr._is_valid_text(garbage, "en"))
        self.assertTrue(mgr._is_valid_text("This is a real English textbook sentence.", "en"))
        self.assertTrue(mgr._is_valid_text("ഈ സമ്മേളനമാണ്‌ പ്രധാനം.", "ml"))


class CameraQualityStabilityTests(SimpleTestCase):
    def test_shadow_and_tilt_detection(self):
        from app.services.vision.image_quality import shadow_and_tilt

        clean = np.full((300, 480, 3), 230, np.uint8)
        self.assertEqual(shadow_and_tilt(clean), {"heavy_shadow": False, "tilted": False})

        shadowed = np.full((300, 480, 3), 230, np.uint8)
        shadowed[:, :200] = 20
        self.assertTrue(shadow_and_tilt(shadowed)["heavy_shadow"])

    def test_returned_page_and_hand_occlusion(self):
        from app.services.vision import VisionService
        from app.services.config import VisionConfig

        cfg = VisionConfig(stable_seconds=0.5, motion_fraction=0.01)
        vis = VisionService(cfg)
        page1 = np.full((240, 320, 3), 235, np.uint8)
        cv2.putText(page1, "Page 1 text", (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (20, 20, 20), 2)
        self.assertFalse(vis.is_page_stable(page1, timestamp=0.0)["stable"])
        self.assertTrue(vis.is_page_stable(page1, timestamp=0.6)["stable"])

        # Hand covers part of the page -> movement resets stability timer
        hand = page1.copy()
        cv2.rectangle(hand, (40, 40), (260, 200), (60, 50, 40), -1)
        res = vis.is_page_stable(hand, timestamp=0.8)
        self.assertTrue(res["moved"])
        self.assertFalse(res["stable"])

        # Returned page detection via PageHistory
        tracker = PageTransitionDetector(vision=VisionService(VisionConfig(stable_seconds=0)))
        page2 = np.full((240, 320, 3), 235, np.uint8)
        cv2.putText(page2, "Page 2 different", (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (20, 20, 20), 2)
        self.assertTrue(tracker.submit(page1, "Page 1 text", "s1")["accepted"])
        self.assertTrue(tracker.submit(page2, "Page 2 different", "s1")["accepted"])
        self.assertFalse(tracker.submit(page1, "Page 1 text", "s1")["accepted"])


class ProcessingFailureRecoveryTests(TestCase):
    def test_report_timeout_has_clear_message_and_verify_recovers(self):
        from unittest import mock
        from django.contrib.auth.models import User
        from app.reader import manager

        user, _ = User.objects.get_or_create(username="proc_test_user")
        session = manager.active_session(user.id)
        job = manager.Job(user.id, session.id, "camera")
        events = []
        with mock.patch.object(manager.hub, "publish", side_effect=lambda u, e, s, d: events.append((e, d))):
            job.report(TimeoutError("AI service timed out"))
            with mock.patch.object(manager.layout_analyzer, "analyze", side_effect=RuntimeError("boom")):
                verified = job.verify({"text": "Original OCR text", "language": "en"}, frame=np.zeros((20, 20, 3), np.uint8))
        err = next(d for e, d in events if e == "error")
        self.assertEqual(err["code"], "processing_timeout")
        self.assertNotIn("See server log", err["message"])
        self.assertEqual(verified["text"], "Original OCR text")

    def test_auto_language_switches_and_syncs_preference(self):
        from unittest import mock
        from django.contrib.auth.models import User
        from django.test import override_settings
        from app.accounts.models import UserPreference
        from app.reader import manager

        user, _ = User.objects.get_or_create(username="auto_lang_user")
        pref = manager.preference(user.id)
        pref.language = "ml"
        pref.save()
        sess = manager.active_session(user.id)
        job = manager.Job(user.id, sess.id, "camera")

        with override_settings(AI_MODE="hybrid", AUTO_LANGUAGE=True, OCR_LANGUAGES=["en", "ml", "hi"]), \
             mock.patch.object(manager.local_ai, "detect_language", return_value="en"), \
             mock.patch.object(manager.adapters, "extract_text",
                               return_value={"text": "English textbook page.", "language": "en", "confidence": 0.9}), \
             mock.patch.object(job, "quick_read", return_value=None):
            res = job.read_image(np.full((40, 40, 3), 230, np.uint8))
        self.assertEqual(res["language"], "en")
        self.assertEqual(job.language, "en")
        self.assertEqual(UserPreference.objects.get(user=user).language, "en")

