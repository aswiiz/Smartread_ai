"""Token accounting, runtime telemetry, and usage quota helpers."""
import contextlib
import logging
import os
import threading
import time
from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone

log = logging.getLogger(__name__)
APP_START_TIME = time.monotonic()
_local = threading.local()
_SENSITIVE_KEYS = ("key", "token", "secret", "password", "authorization", "cookie", "session")


def set_current_user_id(user_id):
    _local.user_id = user_id


def get_current_user_id():
    return getattr(_local, "user_id", None)


@contextlib.contextmanager
def user_context(user_id):
    prev = get_current_user_id()
    set_current_user_id(user_id)
    try:
        yield
    finally:
        set_current_user_id(prev)


def _resolve_user_id(user_id=None):
    if user_id is not None:
        return user_id
    ctx_id = get_current_user_id()
    if ctx_id is not None:
        return ctx_id
    from app.accounts.models import get_default_user
    return get_default_user().id


def _extract_usage(usage_metadata):
    """Safely extract (prompt, completion, total, metadata_present) from dict or SDK object."""
    if not usage_metadata:
        return 0, 0, 0, False
    if isinstance(usage_metadata, dict):
        prompt = usage_metadata.get("promptTokenCount") or 0
        completion = usage_metadata.get("candidatesTokenCount") or 0
        total = usage_metadata.get("totalTokenCount")
    else:
        prompt = getattr(usage_metadata, "prompt_token_count", None) or 0
        completion = getattr(usage_metadata, "candidates_token_count", None) or 0
        total = getattr(usage_metadata, "total_token_count", None)
    prompt = max(0, int(prompt))
    completion = max(0, int(completion))
    if total is None:
        total = prompt + completion
    total = max(0, int(total))
    present = any(v > 0 for v in (prompt, completion, total))
    return prompt, completion, total, present


def record_gemini_usage(
    request_id,
    operation,
    model,
    usage_metadata=None,
    *,
    user_id=None,
    cached=False,
    latency_ms=0.0,
    success=True,
    error_code="",
):
    """Record a single Gemini request idempotently by request_id."""
    if not request_id:
        return None
    try:
        from .models import GeminiUsageRecord

        uid = _resolve_user_id(user_id)
        if cached:
            prompt, completion, total, present = 0, 0, 0, False
        else:
            prompt, completion, total, present = _extract_usage(usage_metadata)

        with transaction.atomic():
            obj, _created = GeminiUsageRecord.objects.get_or_create(
                request_id=str(request_id)[:64],
                defaults={
                    "user_id": uid,
                    "operation": str(operation or "verify")[:32],
                    "model": str(model or "")[:80],
                    "prompt_tokens": prompt,
                    "completion_tokens": completion,
                    "total_tokens": total,
                    "metadata_present": present,
                    "cached": bool(cached),
                    "latency_ms": float(latency_ms or 0.0),
                    "success": bool(success),
                    "error_code": str(error_code or "")[:64],
                },
            )
            return obj
    except IntegrityError:
        return None
    except Exception as exc:
        log.debug("Failed to record Gemini usage: %s", exc)
        return None


def _sanitize_metadata(metadata):
    if not isinstance(metadata, dict):
        return {}
    clean = {}
    for k, v in metadata.items():
        ks = str(k)
        if any(s in ks.lower() for s in _SENSITIVE_KEYS):
            continue
        if isinstance(v, (str, int, float, bool)) or v is None:
            clean[ks[:48]] = v[:180] if isinstance(v, str) else v
    return clean


def record_event(
    category,
    event_type,
    *,
    level="info",
    language="",
    provider="",
    message="",
    latency_ms=None,
    confidence=None,
    success=True,
    metadata=None,
):
    """Persist a sanitized TelemetryEvent without ever breaking the caller."""
    try:
        from .models import TelemetryEvent

        TelemetryEvent.objects.create(
            category=str(category)[:24],
            level=level if level in ("info", "warning", "error") else "info",
            language=str(language or "")[:10],
            provider=str(provider or "")[:40],
            event_type=str(event_type)[:64],
            message=str(message or "")[:255],
            latency_ms=float(latency_ms) if latency_ms is not None else None,
            confidence=float(confidence) if confidence is not None else None,
            success=bool(success),
            metadata=_sanitize_metadata(metadata),
        )
    except Exception as exc:
        log.debug("Failed to record telemetry event: %s", exc)


def get_user_token_limit(user):
    from app.accounts.models import UserPreference
    from .models import SystemSettings

    pref = UserPreference.objects.filter(user=user).first()
    if pref and pref.token_limit:
        return int(pref.token_limit)
    sys_cfg = SystemSettings.get_solo()
    if sys_cfg.default_token_limit:
        return int(sys_cfg.default_token_limit)
    return int(os.environ.get("GEMINI_MONTHLY_TOKEN_LIMIT") or 100000)


def get_usage_summary(user):
    """Aggregate tracked Gemini API usage for the current monthly period."""
    from .models import GeminiUsageRecord

    now = timezone.localtime(timezone.now())
    period_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    agg = GeminiUsageRecord.objects.filter(
        user=user,
        created_at__gte=period_start,
        success=True,
    ).aggregate(
        prompt=Sum("prompt_tokens"),
        completion=Sum("completion_tokens"),
        total=Sum("total_tokens"),
    )
    prompt_used = int(agg["prompt"] or 0)
    completion_used = int(agg["completion"] or 0)
    total_used = int(agg["total"] or (prompt_used + completion_used))
    token_limit = max(1, get_user_token_limit(user))
    remaining = max(0, token_limit - total_used)

    return {
        "success": True,
        "promptTokensUsed": prompt_used,
        "completionTokensUsed": completion_used,
        "totalTokensUsed": total_used,
        "tokenLimit": token_limit,
        "remainingTokens": remaining,
        "billingPeriodResetDate": None,
        "period": "monthly",
        "source": "tracked_api_calls",
    }


def is_gemini_verification_enabled():
    try:
        from .models import SystemSettings
        return SystemSettings.get_solo().gemini_verification_enabled
    except Exception:
        return True


def uptime_seconds():
    return round(max(0.0, time.monotonic() - APP_START_TIME), 1)
