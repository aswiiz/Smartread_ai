"""Automated unit and integration tests for Hybrid OCR Manager."""
import time
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np
from django.test import SimpleTestCase, override_settings

from app.reader import adapters, local_ai
from app.services.ocr import HybridOCRManager
from app.services.ocr.language_support import (
    EASYOCR,
    REQUIRED_TRAINEDDATA,
    TESSERACT,
    easyocr_installed,
    resolve_tesseract_cmd,
    verify_traineddata,
)
from app.services.ocr.normalization import normalize
from app.services.vision.preprocessing import (
    adaptive_binarize,
    detect_page,
    preprocess,
    rotate_image,
)


def cer(reference, hypothesis):
    """Character Error Rate using Levenshtein distance."""
    r, h = list(reference), list(hypothesis)
    if not r:
        return 0.0 if not h else 1.0
    dp = list(range(len(h) + 1))
    for i, rc in enumerate(r, 1):
        prev, dp[0] = dp[0], i
        for j, hc in enumerate(h, 1):
            cur = dp[j]
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev + (0 if rc == hc else 1))
            prev = cur
    return dp[-1] / len(r)


def wer(reference, hypothesis):
    """Word Error Rate using Levenshtein distance."""
    r, h = reference.split(), hypothesis.split()
    if not r:
        return 0.0 if not h else 1.0
    dp = list(range(len(h) + 1))
    for i, rw in enumerate(r, 1):
        prev, dp[0] = dp[0], i
        for j, hw in enumerate(h, 1):
            cur = dp[j]
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev + (0 if rw == hw else 1))
            prev = cur
    return dp[-1] / len(r)


def sample_page(lines=("Chapter 1: Water", "Water moves in a cycle.", "Evaporation rises.")):
    img = np.full((720, 900, 3), 235, np.uint8)
    for i, line in enumerate(lines):
        cv2.putText(img, line, (40, 90 + i * 70), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 20), 2, cv2.LINE_AA)
    return img


class StubEngine:
    def __init__(self, name, supported=("en", "hi", "ml"), result=("ok", 0.9), exc=None, delay=0.0, enabled=True):
        self.name = name
        self.supported = set(supported)
        self.result = result
        self.exc = exc
        self.delay = delay
        self.enabled = enabled
        self.calls = []
        self.closed = False

    def is_available(self):
        return self.enabled

    def executable(self):
        return "mock-tesseract" if self.enabled else None

    def supports(self, language):
        return self.enabled and language in self.supported

    def recognize(self, image, language):
        self.calls.append((language, image.shape))
        if self.delay:
            time.sleep(self.delay)
        if self.exc is not None:
            raise self.exc
        return self.result

    def close(self):
        self.closed = True


class DependencyChecksTests(unittest.TestCase):
    def test_language_maps_match_policy(self):
        self.assertIn("en", EASYOCR)
        self.assertIn("hi", EASYOCR)
        self.assertNotIn("ml", EASYOCR)
        self.assertEqual(TESSERACT, {"en": "eng", "hi": "hin", "ml": "mal"})
        self.assertEqual(REQUIRED_TRAINEDDATA, ("eng", "hin", "mal"))

    def test_diagnostics_report_real_environment_without_crashing(self):
        mgr = HybridOCRManager(cloud_configured=False, cloud_ocr_fallback=True)
        try:
            diag = mgr.diagnostics()
        finally:
            mgr.close()
        self.assertEqual(diag["easyocr"]["installed"], easyocr_installed())
        self.assertIn("traineddata", diag["tesseract"])
        self.assertEqual(set(diag["tesseract"]["traineddata"].keys()), {"eng", "hin", "mal"})
        self.assertFalse(diag["cloud"]["configured"])
        self.assertEqual(diag["languages"]["en"]["route"], ["easyocr", "tesseract"])
        self.assertEqual(diag["languages"]["hi"]["route"], ["easyocr", "tesseract"])
        self.assertEqual(diag["languages"]["ml"]["route"], ["tesseract"])

    def test_tesseract_traineddata_verification_shape(self):
        info = verify_traineddata()
        self.assertIn("executable", info)
        self.assertIn("available", info)
        self.assertIn("traineddata", info)
        self.assertEqual(info["executable"], resolve_tesseract_cmd())


class UnicodeNormalizationTests(unittest.TestCase):
    def test_preserves_malayalam_zwj_and_vowel_signs(self):
        text = "കേരളം  \u200d  വിദ്യാഭ്യാസം\r\n\r\n\r\nപുസ്തകം   പേജ് 1"
        out = normalize(text)
        self.assertIn("കേരളം", out)
        self.assertIn("\u200d", out)
        self.assertIn("വിദ്യാഭ്യാസം", out)
        self.assertIn("\n\nപുസ്തകം പേജ് 1", out)

    def test_preserves_hindi_devanagari_matras(self):
        text = "  पुस्तक   पृष्ठ   १ \r\n हिंदी  पाठ्यक्रम  "
        out = normalize(text)
        self.assertEqual(out, "पुस्तक पृष्ठ १\nहिंदी पाठ्यक्रम")

    def test_cer_and_wer_helpers(self):
        self.assertEqual(cer("hello", "hello"), 0.0)
        self.assertEqual(wer("the water cycle", "the water cycle"), 0.0)
        self.assertGreater(cer("hello", "hullo"), 0.0)
        self.assertGreater(wer("the water cycle", "the rain cycle"), 0.0)


class PreprocessingPipelineTests(unittest.TestCase):
    def test_detect_page_positive_and_negative(self):
        page = sample_page()
        self.assertTrue(detect_page(page)["detected"])
        blank_dark = np.full((300, 300, 3), 10, np.uint8)
        blank_white = np.full((300, 300, 3), 240, np.uint8)
        self.assertFalse(detect_page(blank_dark)["detected"])
        self.assertFalse(detect_page(blank_white)["detected"])

    def test_adaptive_threshold_and_rotation(self):
        page = sample_page()
        out = preprocess(page, denoise=True, enhance=True, correct_perspective=True, adaptive_threshold=True)
        self.assertEqual(out.ndim, 2)
        self.assertEqual(set(np.unique(out)).issubset({0, 255}), True)
        binary = adaptive_binarize(cv2.cvtColor(page, cv2.COLOR_BGR2GRAY))
        self.assertEqual(binary.ndim, 2)
        rot = rotate_image(page, 90)
        self.assertEqual(rot.shape[:2], (page.shape[1], page.shape[0]))


class HybridRoutingTests(unittest.TestCase):
    def make_mgr(self, easy, tess, **kwargs):
        return HybridOCRManager(
            engines={"easyocr": easy, "tesseract": tess},
            preprocess_enabled=False,
            **kwargs,
        )

    def test_english_routes_to_easyocr_primary(self):
        easy = StubEngine("easyocr", ("en", "hi"), result=("Hello textbook", 0.91))
        tess = StubEngine("tesseract", ("en", "hi", "ml"), result=("Tesseract text", 0.85))
        mgr = self.make_mgr(easy, tess)
        try:
            r = mgr.extract_text(sample_page(), "en")
        finally:
            mgr.close()
        self.assertTrue(r["success"])
        self.assertEqual(r["engine"], "easyocr")
        self.assertEqual(r["text"], "Hello textbook")
        self.assertFalse(r["fallback_used"])
        self.assertEqual(len(easy.calls), 1)
        self.assertEqual(len(tess.calls), 0)

    def test_hindi_routes_to_easyocr_primary(self):
        easy = StubEngine("easyocr", ("en", "hi"), result=("हिंदी पाठ्यपुस्तक", 0.88))
        tess = StubEngine("tesseract", ("en", "hi", "ml"), result=("fallback", 0.85))
        mgr = self.make_mgr(easy, tess)
        try:
            r = mgr.extract_text(sample_page(), "hi")
        finally:
            mgr.close()
        self.assertTrue(r["success"])
        self.assertEqual(r["engine"], "easyocr")
        self.assertEqual(r["text"], "हिंदी पाठ्यपुस्तक")
        self.assertEqual(len(tess.calls), 0)

    def test_malayalam_routes_to_tesseract_primary(self):
        easy = StubEngine("easyocr", ("en", "hi"), result=("wrong", 0.99))
        tess = StubEngine("tesseract", ("en", "hi", "ml"), result=("മലയാളം പാഠപുസ്തകം", 0.91))
        mgr = self.make_mgr(easy, tess)
        try:
            r = mgr.extract_text(sample_page(), "ml")
        finally:
            mgr.close()
        self.assertTrue(r["success"])
        self.assertEqual(r["engine"], "tesseract")
        self.assertEqual(r["text"], "മലയാളം പാഠപുസ്തകം")
        self.assertEqual(len(easy.calls), 0)

    def test_english_falls_back_to_tesseract_on_easyocr_failure(self):
        easy = StubEngine("easyocr", ("en", "hi"), exc=RuntimeError("boom"))
        tess = StubEngine("tesseract", ("en", "hi", "ml"), result=("Recovered by Tesseract", 0.82))
        mgr = self.make_mgr(easy, tess)
        try:
            r = mgr.extract_text(sample_page(), "en")
        finally:
            mgr.close()
        self.assertTrue(r["success"])
        self.assertEqual(r["engine"], "tesseract")
        self.assertTrue(r["fallback_used"])

    def test_low_confidence_triggers_cloud_fallback_when_configured(self):
        easy = StubEngine("easyocr", ("en", "hi"), result=("blurry text", 0.42))
        tess = StubEngine("tesseract", ("en", "hi", "ml"), result=("still blurry", 0.48))
        cloud = mock.Mock(return_value={"text": "Accurate cloud text", "provider": "gemini", "confidence": None})
        mgr = self.make_mgr(
            easy,
            tess,
            confidence_threshold=0.60,
            cloud_ocr_fallback=True,
            cloud_configured=True,
            cloud_ocr_fn=cloud,
        )
        try:
            r = mgr.extract_text(sample_page(), "en")
        finally:
            mgr.close()
        self.assertTrue(r["success"])
        self.assertEqual(r["engine"], "gemini")
        self.assertEqual(r["cloud_status"], "used")
        self.assertTrue(r["fallback_used"])
        cloud.assert_called_once()

    def test_failed_local_triggers_cloud_fallback(self):
        easy = StubEngine("easyocr", (), enabled=False)
        tess = StubEngine("tesseract", (), enabled=False)
        cloud = mock.Mock(return_value={"text": "മലയാളം", "provider": "gemini", "confidence": None})
        mgr = self.make_mgr(
            easy,
            tess,
            cloud_ocr_fallback=True,
            cloud_configured=True,
            cloud_ocr_fn=cloud,
        )
        try:
            r = mgr.extract_text(sample_page(), "ml")
        finally:
            mgr.close()
        self.assertTrue(r["success"])
        self.assertEqual(r["text"], "മലയാളം")
        self.assertEqual(r["engine"], "gemini")

    def test_missing_cloud_credentials_do_not_crash(self):
        easy = StubEngine("easyocr", ("en", "hi"), result=("", 0.0))
        tess = StubEngine("tesseract", ("en", "hi", "ml"), result=("", 0.0))
        mgr = self.make_mgr(easy, tess, cloud_ocr_fallback=True, cloud_configured=False, cloud_ocr_fn=None)
        try:
            r = mgr.extract_text(sample_page(), "en")
        finally:
            mgr.close()
        self.assertFalse(r["success"])
        self.assertEqual(r["cloud_status"], "unavailable_no_credentials")
        self.assertEqual(r["error"], "no_text_found")

    def test_missing_malayalam_traineddata_returns_clear_error(self):
        easy = StubEngine("easyocr", ("en", "hi"))
        tess = StubEngine("tesseract", ("en", "hi"), enabled=True)  # missing 'ml'
        mgr = self.make_mgr(easy, tess, cloud_ocr_fallback=True, cloud_configured=False)
        try:
            r = mgr.extract_text(sample_page(), "ml")
        finally:
            mgr.close()
        self.assertFalse(r["success"])
        self.assertIn("language_model_missing", r["error"])

    def test_low_confidence_without_cloud_returns_low_confidence(self):
        easy = StubEngine("easyocr", ("en", "hi"), result=("weak guess", 0.35))
        tess = StubEngine("tesseract", ("en", "hi", "ml"), result=("weaker guess", 0.25))
        mgr = self.make_mgr(easy, tess, confidence_threshold=0.60, cloud_ocr_fallback=False)
        try:
            r = mgr.extract_text(sample_page(), "en")
        finally:
            mgr.close()
        self.assertFalse(r["success"])
        self.assertEqual(r["error"], "low_confidence")
        self.assertEqual(r["text"], "weak guess")
        self.assertEqual(r["cloud_status"], "disabled")

    def test_timeout_handled_cleanly(self):
        easy = StubEngine("easyocr", ("en", "hi"), delay=1.5)
        tess = StubEngine("tesseract", (), enabled=False)
        mgr = self.make_mgr(easy, tess, ocr_timeout=1, cloud_ocr_fallback=False)
        try:
            r = mgr.extract_text(sample_page(), "en")
        finally:
            mgr.close()
        self.assertFalse(r["success"])
        self.assertEqual(r["error"], "ocr_timeout")

    def test_engine_instance_reused_and_closed(self):
        easy = StubEngine("easyocr", ("en", "hi"), result=("Page 1", 0.9))
        tess = StubEngine("tesseract", ("en", "hi", "ml"))
        mgr = self.make_mgr(easy, tess)
        mgr.extract_text(sample_page(), "en")
        mgr.extract_text(sample_page(), "en")
        self.assertEqual(len(easy.calls), 2)
        mgr.close()
        self.assertTrue(easy.closed)
        self.assertTrue(tess.closed)

    def test_invalid_language_and_image(self):
        mgr = self.make_mgr(StubEngine("easyocr"), StubEngine("tesseract"))
        try:
            self.assertIn("unsupported_language", mgr.extract_text(sample_page(), "fr")["error"])
            self.assertIn("invalid_image", mgr.extract_text(b"not-an-image", "en")["error"])
        finally:
            mgr.close()


class HybridAdapterIntegrationTests(SimpleTestCase):
    @override_settings(AI_MODE="hybrid")
    def test_adapter_routes_hybrid_mode_and_includes_engine(self):
        easy = StubEngine("easyocr", ("en", "hi"), result=("Hello hybrid", 0.92))
        tess = StubEngine("tesseract", ("en", "hi", "ml"), result=("മലയാളം", 0.89))
        mgr = HybridOCRManager(engines={"easyocr": easy, "tesseract": tess}, preprocess_enabled=False)
        try:
            with mock.patch.object(local_ai, "get_hybrid_ocr", return_value=mgr):
                r_en = adapters.extract_text(sample_page(), "en")
                r_ml = adapters.extract_text(sample_page(), "ml")
        finally:
            mgr.close()
        self.assertEqual((r_en["text"], r_en["engine"], r_en["language"]), ("Hello hybrid", "easyocr", "en"))
        self.assertEqual((r_ml["text"], r_ml["engine"], r_ml["language"]), ("മലയാളം", "tesseract", "ml"))

    @override_settings(AI_MODE="hybrid")
    def test_missing_engine_raises_structured_ocr_error(self):
        easy = StubEngine("easyocr", (), enabled=False)
        tess = StubEngine("tesseract", (), enabled=False)
        mgr = HybridOCRManager(
            engines={"easyocr": easy, "tesseract": tess},
            preprocess_enabled=False,
            cloud_ocr_fallback=True,
            cloud_configured=False,
        )
        try:
            with mock.patch.object(local_ai, "get_hybrid_ocr", return_value=mgr):
                with self.assertRaises(local_ai.OCRError) as ctx:
                    adapters.extract_text(sample_page(), "en")
        finally:
            mgr.close()
        self.assertEqual(ctx.exception.code, "ocr_engine_unavailable")


@unittest.skipUnless(
    resolve_tesseract_cmd() and (Path(__file__).resolve().parents[1] / "samples" / "page1.png").is_file(),
    "Real Tesseract binary or sample images not available",
)
class RealTesseractSampleTests(unittest.TestCase):
    def test_real_english_sample_if_installed(self):
        info = verify_traineddata()
        if not info["traineddata"]["eng"]:
            self.skipTest("eng.traineddata not installed")
        img_path = Path(__file__).resolve().parents[1] / "samples" / "page1.png"
        mgr = HybridOCRManager(easyocr_enabled=False, tesseract_enabled=True, cloud_ocr_fallback=False)
        try:
            r = mgr.extract_text(str(img_path), "en")
        finally:
            mgr.close()
        self.assertTrue(r["success"], r)
        self.assertIn("water", r["text"].lower())


if __name__ == "__main__":
    unittest.main()
