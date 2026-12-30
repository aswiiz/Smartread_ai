import io
import json
import warnings

import cv2
import numpy as np
from django.conf import settings
from django.http import FileResponse, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from PIL import Image

from app.accounts.models import get_active_user
from . import audio as audio_store, manager, speech, telemetry
from .http import ReaderError, api, fail, ok
from .models import AudioAsset


@ensure_csrf_cookie
def workspace(request):
    return render(request, "reader/workspace.html", {"ai_mode": settings.AI_MODE})


def _json(request):
    try:
        body = json.loads(request.body or b"{}")
    except (ValueError, UnicodeDecodeError):
        body = None
    if not isinstance(body, dict):
        raise ReaderError("invalid_json", "Send a JSON object.")
    return body


@api("POST")
def start(request):
    return ok(manager.start(get_active_user(request)), 202)


@api("POST")
def stop(request):
    return ok({"session": manager.stop(get_active_user(request))})


@api("POST")
def pause(request):
    return ok(manager.pause(get_active_user(request), True))


@api("POST")
def resume(request):
    return ok(manager.pause(get_active_user(request), False))


def decode_upload(upload):
    if upload.size > settings.UPLOAD_MAX_BYTES:
        raise ReaderError("file_too_large", "Image is too large.", 413)
    raw = upload.read()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with Image.open(io.BytesIO(raw)) as im:
                if im.format not in ("JPEG", "PNG", "WEBP"):
                    raise ReaderError("unsupported_type", "Use JPEG, PNG or WEBP.", 415)
                if im.width * im.height > settings.UPLOAD_MAX_PIXELS:
                    raise ReaderError("file_too_large", "Image dimensions are too large.", 413)
        image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    except ReaderError:
        raise
    except Exception:
        image = None
    if image is None:
        raise ReaderError("unsupported_type", "The file is not a readable image.", 415)
    return image


@api("POST")
def upload(request):
    file = request.FILES.get("image")
    if not file:
        raise ReaderError("missing_file", "Send the file in the 'image' field.")
    return ok(manager.submit(get_active_user(request), "image", decode_upload(file)), 202)


@api("POST")
def text(request):
    value = _json(request).get("text")
    if not isinstance(value, str) or not value.strip() or len(value) > settings.TEXT_MAX_CHARS:
        raise ReaderError("invalid_text", f"text must be 1-{settings.TEXT_MAX_CHARS} characters.")
    return ok(manager.submit(get_active_user(request), "text", value.strip()), 202)


@api("GET", "POST")
def preferences(request):
    changes = _json(request) if request.method == "POST" else {}
    return ok(manager.set_preferences(get_active_user(request), changes))


@api("GET")
def voices(request):
    return ok({"voices": speech.catalogue()})


@api("GET")
def usage(request):
    user = get_active_user(request)
    return JsonResponse(telemetry.get_usage_summary(user))


@api("GET")
def audio(request, token):
    asset = AudioAsset.objects.filter(token=token, user=get_active_user(request),
                                      expires_at__gt=timezone.now()).first()
    path = asset and audio_store.directory() / asset.filename
    if not path or not path.is_file():
        return fail("not_found", "Audio not found or expired.", 404)
    response = FileResponse(path.open("rb"), content_type=asset.content_type)
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response
