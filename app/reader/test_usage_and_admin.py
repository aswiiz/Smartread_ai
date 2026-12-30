"""Tests for Gemini token usage accounting, /api/usage, /settings/, and private /admin dashboard."""
import json
import os
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, TestCase, override_settings

from app.accounts.models import UserPreference
from app.camera.manager import get_camera
from app.reader import telemetry
from app.reader.models import GeminiUsageRecord, SystemSettings


@override_settings(ALLOWED_HOSTS=["127.0.0.1", "localhost", "testserver"])
class UsageAndAdminTests(TestCase):
    def setUp(self):
        cache.clear()
        self.User = get_user_model()
        self.normal_user = self.User.objects.create_user(username="reader1", password="userpass123")
        UserPreference.objects.create(user=self.normal_user)
        self.admin_password = "StrongAdminPassword!99"
        with mock.patch.dict(os.environ, {"ADMIN_INITIAL_PASSWORD": self.admin_password}):
            call_command("ensure_admin")
        self.admin_user = self.User.objects.get(username="techadmin")

    def test_ensure_admin_does_not_overwrite_existing_password(self):
        with mock.patch.dict(os.environ, {"ADMIN_INITIAL_PASSWORD": "DifferentPassword!123"}):
            call_command("ensure_admin")
        self.admin_user.refresh_from_db()
        self.assertTrue(self.admin_user.check_password(self.admin_password))
        self.assertFalse(self.admin_user.check_password("DifferentPassword!123"))

    def test_ensure_admin_repairs_permissions_without_resetting_password(self):
        self.User.objects.filter(pk=self.admin_user.pk).update(
            is_active=False, is_staff=False, is_superuser=False
        )
        with mock.patch.dict(os.environ, {"ADMIN_INITIAL_PASSWORD": "DifferentPassword!123"}):
            call_command("ensure_admin")
        self.admin_user.refresh_from_db()
        self.assertTrue(self.admin_user.is_active)
        self.assertTrue(self.admin_user.is_staff)
        self.assertTrue(self.admin_user.is_superuser)
        self.assertTrue(self.admin_user.check_password(self.admin_password))

    def test_owner_dashboard_and_apis_work_without_login(self):
        c = Client()
        r_login = c.get("/owner/login/")
        self.assertEqual(r_login.status_code, 302)
        self.assertEqual(r_login["Location"], "/owner/")

        for path in ("/owner", "/owner/"):
            dash = c.get(path)
            self.assertEqual(dash.status_code, 200)
            self.assertContains(dash, "Owner")

        with mock.patch.object(get_camera(), "start", side_effect=AssertionError("Must not start camera")) as _:
            ov = c.get("/owner/api/overview/")
        self.assertEqual(ov.status_code, 200)
        body = ov.json()
        self.assertTrue(body["ok"])
        self.assertIn("ocr", body)
        self.assertIn("gemini", body)
        self.assertIn("camera", body)
        self.assertIn("health", body)

        logs = c.get("/owner/api/logs/")
        self.assertEqual(logs.status_code, 200)

        cfg = c.post(
            "/owner/api/config/",
            data=json.dumps({"default_token_limit": 250000, "gemini_verification_enabled": False}),
            content_type="application/json",
        )
        self.assertEqual(cfg.status_code, 200)
        self.assertEqual(SystemSettings.get_solo().default_token_limit, 250000)
        self.assertFalse(SystemSettings.get_solo().gemini_verification_enabled)

    def test_no_credentials_or_admin_links_exposed_in_user_pages(self):
        c = Client()
        c.force_login(self.normal_user)
        for path in ("/", "/settings/"):
            html = c.get(path).content.decode()
            self.assertNotIn("/owner", html)
            self.assertNotIn(self.admin_password, html)

    def test_settings_page_states_and_disclaimer(self):
        c = Client()
        c.force_login(self.normal_user)
        html = c.get("/settings/").content.decode()
        self.assertIn("usage-loading", html)
        self.assertIn("usage-empty", html)
        self.assertIn("usage-error", html)
        self.assertIn("usage-retry", html)
        self.assertIn(
            "Estimated from tracked API calls. Gemini usageMetadata provides per-request token counts and does not expose a live account balance.",
            html,
        )

    def test_usage_accounting_idempotency_missing_metadata_and_quota(self):
        # Record a normal call
        telemetry.record_gemini_usage(
            "req-1", "verify", "gemini-3.5-flash-lite",
            {"promptTokenCount": 1200, "candidatesTokenCount": 300, "totalTokenCount": 1500},
            user_id=self.normal_user.id,
        )
        # Retried request with same request_id must NOT double count
        telemetry.record_gemini_usage(
            "req-1", "verify", "gemini-3.5-flash-lite",
            {"promptTokenCount": 1200, "candidatesTokenCount": 300, "totalTokenCount": 1500},
            user_id=self.normal_user.id,
        )
        # Missing usageMetadata must be handled safely
        telemetry.record_gemini_usage(
            "req-missing", "verify", "gemini-3.5-flash-lite", None,
            user_id=self.normal_user.id,
        )
        self.assertEqual(GeminiUsageRecord.objects.filter(user=self.normal_user).count(), 2)
        self.assertFalse(GeminiUsageRecord.objects.get(request_id="req-missing").metadata_present)

        c = Client()
        c.force_login(self.normal_user)
        res = c.get("/api/usage")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["promptTokensUsed"], 1200)
        self.assertEqual(data["completionTokensUsed"], 300)
        self.assertEqual(data["totalTokensUsed"], 1500)
        self.assertEqual(data["tokenLimit"], 100000)
        self.assertEqual(data["remainingTokens"], 98500)
        self.assertIsNone(data["billingPeriodResetDate"])
        self.assertEqual(data["period"], "monthly")
        self.assertEqual(data["source"], "tracked_api_calls")
