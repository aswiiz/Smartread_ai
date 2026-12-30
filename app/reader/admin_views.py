"""Private Admin Dashboard views, authentication, and monitoring APIs."""
import functools
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout
import logging
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db import connection
from django.db.models import Avg, Count, Q, Sum
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods

from app.camera.manager import get_camera
from app.reading_sessions.models import ReadingSession
from app.services.ai import gemini
from app.services.ocr.language_support import (
    TESSERACT,
    easyocr_installed,
    verify_traineddata,
)
from . import hub, telemetry
from .models import GeminiUsageRecord, SystemSettings, TelemetryEvent

_LOGIN_MAX_ATTEMPTS = 5
_LOGIN_LOCKOUT_SECONDS = 900


def _client_ip(request):
    fwd = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def _throttle_key(request, username):
    return f"admin_login_fail:{_client_ip(request)}:{username or 'anon'}"


def _is_admin(user):
    return bool(user and user.is_authenticated and user.is_active and (user.is_staff or user.is_superuser))


def admin_page_required(view):
    @functools.wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("/admin/login/")
        if not _is_admin(request.user):
            return HttpResponseForbidden("Administrator access required.")
        return view(request, *args, **kwargs)
    return wrapper


def admin_api_required(view):
    @functools.wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"ok": False, "error": "Authentication required."}, status=401)
        if not _is_admin(request.user):
            return JsonResponse({"ok": False, "error": "Administrator access required."}, status=403)
        return view(request, *args, **kwargs)
    return wrapper


@ensure_csrf_cookie
@require_http_methods(["GET", "POST"])
def admin_login(request):
    if _is_admin(request.user):
        return redirect("/admin/")
    error = None
    status_code = 200
    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""
        tkey = _throttle_key(request, username)
        attempts = cache.get(tkey, 0)
        if attempts >= _LOGIN_MAX_ATTEMPTS:
            error = "Too many failed login attempts. Try again in 15 minutes."
            status_code = 429
        else:
            user = authenticate(request, username=username, password=password)
            if _is_admin(user):
                cache.delete(tkey)
                login(request, user)
                return redirect("/admin/")
            if username == "techadmin":
                U = get_user_model()
                existing = U.objects.filter(username="techadmin").first()
                if existing is None:
                    logging.getLogger(__name__).warning("Admin login failed: techadmin user does not exist in DB.")
                elif not (existing.is_active and (existing.is_staff or existing.is_superuser)):
                    logging.getLogger(__name__).warning("Admin login failed: techadmin lacks active/staff/superuser flags.")
                else:
                    logging.getLogger(__name__).warning("Admin login failed: password mismatch for techadmin.")
            cache.set(tkey, attempts + 1, timeout=_LOGIN_LOCKOUT_SECONDS)
            error = "Invalid administrator credentials."
            status_code = 403
    return render(request, "admin_dashboard/login.html", {"error": error}, status=status_code)


@require_http_methods(["POST"])
def admin_logout(request):
    logout(request)
    return redirect("/admin/login/")


@ensure_csrf_cookie
@admin_page_required
def dashboard(request):
    return render(request, "admin_dashboard/dashboard.html", {"admin_user": request.user.username})


def _verify_tesseract():
    cmd = getattr(settings, "TESSERACT_CMD", "tesseract")
    info = verify_traineddata(cmd)
    binary_ok = bool(info.get("available"))
    version = ""
    if info.get("executable"):
        try:
            proc = subprocess.run([info["executable"], "--version"], capture_output=True, text=True, timeout=3)
            version = (proc.stdout or proc.stderr or "").splitlines()[0] if (proc.stdout or proc.stderr) else ""
        except Exception:
            pass
    td_map = info.get("traineddata") or {}
    traineddata_status = {}
    missing_traineddata = []
    for lang in ("en", "ml", "hi"):
        code = TESSERACT[lang]
        ok_data = bool(td_map.get(code))
        traineddata_status[lang] = {"code": code, "available": ok_data, "detail": info.get("error") or ""}
        if not ok_data:
            missing_traineddata.append(code)
    return {
        "enabled": bool(settings.TESSERACT_ENABLED),
        "available": binary_ok,
        "version": version[:80],
        "traineddata": traineddata_status,
        "missing_traineddata": missing_traineddata,
    }


def _ocr_monitoring():
    languages = {}
    for lang in ("en", "ml", "hi"):
        qs = TelemetryEvent.objects.filter(category="ocr", language=lang)
        agg = qs.aggregate(
            total=Count("id"),
            succeeded=Count("id", filter=Q(success=True)),
            failed=Count("id", filter=Q(success=False)),
            avg_latency=Avg("latency_ms"),
            avg_conf=Avg("confidence", filter=Q(confidence__isnull=False)),
        )
        latest = qs.first()
        languages[lang] = {
            "provider": latest.provider if latest else "—",
            "requests": agg["total"] or 0,
            "successful": agg["succeeded"] or 0,
            "failed": agg["failed"] or 0,
            "avg_latency_ms": round(agg["avg_latency"] or 0.0, 1),
            "avg_confidence": round(agg["avg_conf"], 3) if agg["avg_conf"] is not None else None,
        }

    fallbacks = TelemetryEvent.objects.filter(category="ocr", metadata__fallback_used=True).count()
    failures = list(
        TelemetryEvent.objects.filter(category="ocr", success=False)
        .values("language", "message", "created_at")[:10]
    )
    for f in failures:
        f["created_at"] = f["created_at"].isoformat() if f["created_at"] else None

    tess = _verify_tesseract()
    easy_installed = bool(easyocr_installed())
    gemini_key_present = bool(settings.AI_KEYS.get("gemini") or os.environ.get("GEMINI_API_KEY"))

    return {
        "languages": languages,
        "providers": {
            "tesseract": tess,
            "easyocr": {
                "enabled": bool(settings.EASYOCR_ENABLED),
                "installed": easy_installed,
                "available": bool(settings.EASYOCR_ENABLED and easy_installed),
            },
            "gemini_vision": {
                "enabled": bool(gemini.enabled()),
                "available": bool(gemini.enabled() and gemini_key_present),
            },
        },
        "fallback_events": fallbacks,
        "failure_reasons": failures,
    }


def _gemini_monitoring():
    qs = GeminiUsageRecord.objects.all()
    agg = qs.aggregate(
        requests=Count("id"),
        prompt=Sum("prompt_tokens"),
        completion=Sum("completion_tokens"),
        total=Sum("total_tokens"),
        cached=Count("id", filter=Q(cached=True)),
        failed=Count("id", filter=Q(success=False)),
        avg_latency=Avg("latency_ms"),
        timeouts=Count("id", filter=Q(error_code__icontains="Timeout")),
    )
    key_set = bool(settings.AI_KEYS.get("gemini") or os.environ.get("GEMINI_API_KEY"))
    sys_cfg = SystemSettings.get_solo()
    return {
        "configured_model": gemini.setting("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        "connection_status": "configured" if (key_set and sys_cfg.gemini_verification_enabled) else (
            "disabled_by_admin" if not sys_cfg.gemini_verification_enabled else "missing_key"
        ),
        "requests": agg["requests"] or 0,
        "prompt_tokens": int(agg["prompt"] or 0),
        "completion_tokens": int(agg["completion"] or 0),
        "total_tokens": int(agg["total"] or 0),
        "cached_requests": agg["cached"] or 0,
        "failed_requests": agg["failed"] or 0,
        "avg_latency_ms": round(agg["avg_latency"] or 0.0, 1),
        "timeout_counts": agg["timeouts"] or 0,
        "disclaimer": "Estimated from tracked API calls. Gemini usageMetadata does not expose live Google billing balance.",
    }


def _system_health():
    db_ok = False
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
            db_ok = True
    except Exception:
        db_ok = False

    channel_backend = settings.CHANNEL_LAYERS.get("default", {}).get("BACKEND", "in_memory") if hasattr(settings, "CHANNEL_LAYERS") else "in_memory"
    redis_configured = "redis" in str(channel_backend).lower()
    ws_clients = sum(len(v) for v in getattr(hub, "_subscribers", {}).values())
    return {
        "django": "ok",
        "database": "ok" if db_ok else "error",
        "channels_backend": channel_backend,
        "redis_configured": redis_configured,
        "websocket_connections": ws_clients,
        "uptime_seconds": telemetry.uptime_seconds(),
    }


@admin_api_required
@require_http_methods(["GET"])
def api_overview(request):
    User = get_user_model()
    sessions_agg = ReadingSession.objects.aggregate(
        total_sessions=Count("id"),
        total_pages=Sum("page_number"),
    )
    gem_agg = GeminiUsageRecord.objects.aggregate(
        requests=Count("id"),
        prompt=Sum("prompt_tokens"),
        completion=Sum("completion_tokens"),
        errors=Count("id", filter=Q(success=False)),
    )
    ocr_requests = TelemetryEvent.objects.filter(category="ocr").count()
    ocr_errors = TelemetryEvent.objects.filter(category="ocr", success=False).count()
    tts_agg = TelemetryEvent.objects.filter(category="tts").aggregate(
        total=Count("id"),
        succeeded=Count("id", filter=Q(success=True)),
        failed=Count("id", filter=Q(success=False)),
        avg_latency=Avg("latency_ms"),
    )
    cam = get_camera().status()
    sys_cfg = SystemSettings.get_solo()
    duplicate_events = TelemetryEvent.objects.filter(category="reading", event_type="duplicate_page").count()
    transition_errors = TelemetryEvent.objects.filter(category="reading", success=False).count()

    return JsonResponse({
        "ok": True,
        "overview": {
            "total_users": User.objects.count(),
            "total_sessions": sessions_agg["total_sessions"] or 0,
            "total_pages": int(sessions_agg["total_pages"] or 0),
            "total_ocr_requests": ocr_requests,
            "total_gemini_requests": gem_agg["requests"] or 0,
            "total_prompt_tokens": int(gem_agg["prompt"] or 0),
            "total_completion_tokens": int(gem_agg["completion"] or 0),
            "total_api_errors": (gem_agg["errors"] or 0) + ocr_errors,
            "camera_errors": cam.get("frame_failures", 0) + cam.get("busy_errors", 0),
            "tts_errors": tts_agg["failed"] or 0,
            "uptime_seconds": telemetry.uptime_seconds(),
        },
        "ocr": _ocr_monitoring(),
        "gemini": _gemini_monitoring(),
        "camera": cam,
        "speech_and_reading": {
            "tts_providers": list(settings.TTS_PROVIDERS),
            "selected_language": settings.OCR_LANGUAGES[0] if settings.OCR_LANGUAGES else "en",
            "tts_success": tts_agg["succeeded"] or 0,
            "tts_failed": tts_agg["failed"] or 0,
            "avg_speech_ms": round(tts_agg["avg_latency"] or 0.0, 1),
            "reading_sessions": sessions_agg["total_sessions"] or 0,
            "duplicate_page_events": duplicate_events,
            "page_transition_errors": transition_errors,
        },
        "health": _system_health(),
        "config": {
            "default_token_limit": sys_cfg.default_token_limit,
            "gemini_verification_enabled": sys_cfg.gemini_verification_enabled,
        },
    })


@admin_api_required
@require_http_methods(["GET"])
def api_logs(request):
    qs = TelemetryEvent.objects.all()
    level = (request.GET.get("level") or "").strip()
    category = (request.GET.get("category") or "").strip()
    language = (request.GET.get("language") or "").strip()
    if level:
        qs = qs.filter(level=level)
    if category:
        qs = qs.filter(category=category)
    if language:
        qs = qs.filter(language=language)

    page_num = max(1, int(request.GET.get("page") or 1))
    page_size = min(50, max(5, int(request.GET.get("page_size") or 15)))
    paginator = Paginator(qs, page_size)
    page_obj = paginator.get_page(page_num)
    items = [
        {
            "id": e.id,
            "category": e.category,
            "level": e.level,
            "language": e.language,
            "provider": e.provider,
            "event_type": e.event_type,
            "message": e.message,
            "latency_ms": e.latency_ms,
            "confidence": e.confidence,
            "success": e.success,
            "created_at": e.created_at.isoformat(),
        }
        for e in page_obj.object_list
    ]
    return JsonResponse({
        "ok": True,
        "items": items,
        "page": page_obj.number,
        "total_pages": paginator.num_pages,
        "total_items": paginator.count,
    })


@admin_api_required
@require_http_methods(["POST"])
def api_config(request):
    try:
        body = json.loads(request.body or b"{}")
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"ok": False, "error": "Invalid JSON body."}, status=400)

    sys_cfg = SystemSettings.get_solo()
    if "default_token_limit" in body:
        try:
            limit = int(body["default_token_limit"])
        except (TypeError, ValueError):
            return JsonResponse({"ok": False, "error": "default_token_limit must be an integer."}, status=400)
        if limit < 1000 or limit > 100_000_000:
            return JsonResponse({"ok": False, "error": "default_token_limit out of allowed range."}, status=400)
        sys_cfg.default_token_limit = limit

    if "gemini_verification_enabled" in body:
        sys_cfg.gemini_verification_enabled = bool(body["gemini_verification_enabled"])

    sys_cfg.updated_by = request.user
    sys_cfg.save()
    telemetry.record_event(
        "system", "admin_config_updated", level="info",
        message=f"Updated quota={sys_cfg.default_token_limit}, gemini_verify={sys_cfg.gemini_verification_enabled}",
    )
    return JsonResponse({
        "ok": True,
        "config": {
            "default_token_limit": sys_cfg.default_token_limit,
            "gemini_verification_enabled": sys_cfg.gemini_verification_enabled,
        },
    })
