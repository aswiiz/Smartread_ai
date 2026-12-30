"""Tests for AI-powered voice feedback (Gemini, OpenAI, Hugging Face)."""
from unittest import mock

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase, override_settings

from app.reader import manager, providers
from app.services.ai import voice_feedback


class CloudTextProviderTests(SimpleTestCase):
    def run_text(self, keys, *responses):
        replies = [mock.Mock(status_code=s, json=mock.Mock(return_value=b)) for s, b in responses]
        with mock.patch.object(providers.requests, "post", side_effect=replies):
            return providers.cloud_text(
                "Say next page",
                ["gemini", "openai", "huggingface"],
                keys,
                {k: "test-model" for k in providers.CLIENTS},
                5,
            )

    def test_gemini_text(self):
        body = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "Moving to page 2."}]}}]}
        res = self.run_text({"gemini": "k"}, (200, body))
        self.assertEqual(res, {"text": "Moving to page 2.", "provider": "gemini"})

    def test_falls_back_gemini_to_openai_to_huggingface(self):
        hf_body = {"choices": [{"message": {"content": "Page 3 is ready."}}]}
        res = self.run_text(
            {"gemini": "k1", "openai": "k2", "huggingface": "k3"},
            (429, {}),
            (500, {}),
            (200, hf_body),
        )
        self.assertEqual(res, {"text": "Page 3 is ready.", "provider": "huggingface"})

    def test_openai_text(self):
        body = {"status": "completed", "output": [
            {"type": "message", "content": [{"type": "output_text", "text": "Finished page 1."}]}]}
        res = self.run_text({"openai": "k"}, (200, body))
        self.assertEqual(res, {"text": "Finished page 1.", "provider": "openai"})

    def test_no_keys_raises(self):
        self.assertRaises(providers.ProviderError, self.run_text, {})


class VoiceFeedbackServiceTests(SimpleTestCase):
    def setUp(self):
        with voice_feedback._lock:
            voice_feedback._cache.clear()

    @override_settings(
        AI_MODE="hybrid",
        AI_FEEDBACK_ENABLED=True,
        AI_FEEDBACK_PROVIDERS=["gemini", "openai", "huggingface"],
        AI_KEYS={"gemini": "g-key", "openai": "o-key", "huggingface": "h-key"},
        AI_MODELS={"gemini": "g-m", "openai": "o-m", "huggingface": "h-m"},
    )
    def test_next_page_uses_ai_and_caches(self):
        with mock.patch.object(
            providers, "cloud_text", return_value={"text": '"Moving to page 2 now."', "provider": "gemini"}
        ) as call:
            first = voice_feedback.generate("next_page", language="en", page_number=2, snippet="The water cycle")
            second = voice_feedback.generate("next_page", language="en", page_number=2, snippet="The water cycle")
        self.assertEqual(first["text"], "Moving to page 2 now.")
        self.assertEqual(first["provider"], "gemini")
        self.assertFalse(first["cached"])
        self.assertTrue(second["cached"])
        self.assertEqual(call.call_count, 1)

    @override_settings(
        AI_MODE="hybrid",
        AI_FEEDBACK_ENABLED=True,
        AI_KEYS={"gemini": "g-key"},
        AI_MODELS={"gemini": "g-m"},
    )
    def test_rejects_oversized_response_and_falls_back(self):
        with mock.patch.object(providers, "cloud_text", return_value={"text": "x" * 300, "provider": "gemini"}):
            res = voice_feedback.generate("page_finished", language="en", page_number=4)
        self.assertEqual(res["provider"], "fallback")
        self.assertIn("4", res["text"])

    @override_settings(AI_MODE="mock")
    def test_multilingual_fallbacks_in_mock_mode(self):
        for lang in ("en", "ml", "hi"):
            res = voice_feedback.generate("next_page", language=lang, page_number=3)
            self.assertEqual(res["provider"], "fallback")
            self.assertEqual(res["language"], lang)
            self.assertIn("3", res["text"])


@override_settings(AI_MODE="mock")
class ManagerVoiceFeedbackTests(TestCase):
    def test_next_page_emits_voice_feedback(self):
        user = User.objects.create_user("vf_user", password="Str0ng-pass-123")
        session = manager.active_session(user.id)
        job = manager.Job(user.id, session.id, "camera")
        events = []
        with mock.patch.object(manager.hub, "publish", side_effect=lambda u, e, s, d: events.append((e, d))):
            job.next_page({"text": "Hello world.", "language": "en"})
        names = [e for e, _ in events]
        self.assertIn("page_changed", names)
        self.assertIn("voice_feedback", names)
        fb = next(d for e, d in events if e == "voice_feedback")
        self.assertEqual(fb["kind"], "next_page")
        self.assertEqual(fb["page_number"], 1)
        self.assertTrue(fb["message"])
