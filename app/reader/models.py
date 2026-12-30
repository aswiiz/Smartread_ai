import uuid
from django.conf import settings
from django.db import models


class AudioAsset(models.Model):
    token = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    session = models.ForeignKey("reading_sessions.ReadingSession", on_delete=models.CASCADE)
    filename = models.CharField(max_length=80)
    content_type = models.CharField(max_length=30)
    expires_at = models.DateTimeField()


class GeminiUsageRecord(models.Model):
    """Per-request Gemini API token accounting derived from response usageMetadata."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="gemini_usage_records",
    )
    request_id = models.CharField(max_length=64, unique=True)
    operation = models.CharField(max_length=32, default="verify")
    model = models.CharField(max_length=80, blank=True, default="")
    prompt_tokens = models.PositiveIntegerField(default=0)
    completion_tokens = models.PositiveIntegerField(default=0)
    total_tokens = models.PositiveIntegerField(default=0)
    metadata_present = models.BooleanField(default=True)
    cached = models.BooleanField(default=False)
    latency_ms = models.FloatField(default=0.0)
    success = models.BooleanField(default=True)
    error_code = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class SystemSettings(models.Model):
    """Runtime-configurable quota and feature toggles managed by administrators."""

    default_token_limit = models.PositiveIntegerField(default=100000)
    gemini_verification_enabled = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class TelemetryEvent(models.Model):
    """Sanitized runtime telemetry for OCR, Gemini, camera, TTS, and system health."""

    LEVELS = [("info", "Info"), ("warning", "Warning"), ("error", "Error")]

    category = models.CharField(max_length=24, db_index=True)
    level = models.CharField(max_length=12, choices=LEVELS, default="info", db_index=True)
    language = models.CharField(max_length=10, blank=True, default="", db_index=True)
    provider = models.CharField(max_length=40, blank=True, default="")
    event_type = models.CharField(max_length=64, db_index=True)
    message = models.CharField(max_length=255, blank=True, default="")
    latency_ms = models.FloatField(null=True, blank=True)
    confidence = models.FloatField(null=True, blank=True)
    success = models.BooleanField(default=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
