import asyncio
import cv2
import numpy as np
from django.conf import settings
from django.http import StreamingHttpResponse

from app.accounts.models import get_active_user
from app.reader import hub, manager
from app.reader.http import api, fail, ok
from .manager import CameraBusy, get_camera

_clients = 0


def _notify(user):
    hub.publish(user.id, "camera_status", None, get_camera().status())


@api("GET")
def status(request):
    return ok(get_camera().status())


@api("POST")
def start(request):
    user = get_active_user(request)
    try:
        get_camera().start(user.id)
    except CameraBusy as exc:
        return fail("camera_busy", str(exc), 409)
    _notify(user)
    return ok(get_camera().status(), 202)


@api("POST")
def stop(request):
    user = get_active_user(request)
    camera = get_camera()
    if camera.owner not in (None, user.id):
        return fail("camera_busy", "The camera is in use by another user.", 409)
    manager.stop(user)
    camera.stop(user.id)
    _notify(user)
    return ok(camera.status())


@api("POST")
def push_frame(request):
    user = get_active_user(request)
    file = request.FILES.get("image") or request.FILES.get("frame")
    if not file:
        return fail("missing_file", "Send the frame in the 'image' field.")
    if file.size > settings.UPLOAD_MAX_BYTES:
        return fail("file_too_large", "Frame is too large.", 413)
    raw = file.read()
    frame = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        return fail("unsupported_type", "Could not decode camera frame.", 415)
    camera = get_camera()
    try:
        camera.push_frame(user.id, frame)
    except CameraBusy as exc:
        return fail("camera_busy", str(exc), 409)
    return ok(camera.status())


def _encode(frame):
    good, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
    return jpg.tobytes() if good else None


async def _frames(user_id):
    global _clients
    _clients += 1
    camera, last, idle = get_camera(), -1, 0.0
    delay = 1 / settings.MJPEG_FPS
    try:
        while camera.owner == user_id and idle < (30 if camera.state == "starting" else 10):
            frame, seq = camera.get_frame()
            if frame is None or seq == last:
                idle += delay
            else:
                idle, last = 0.0, seq
                jpg = await asyncio.to_thread(_encode, frame)
                if jpg:
                    yield (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                           + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
            await asyncio.sleep(delay)
    finally:
        _clients -= 1


@api("GET")
def stream(request):
    user = get_active_user(request)
    if get_camera().owner != user.id:
        return fail("camera_unavailable", "Start the camera first (or another user has it).", 409)
    if _clients >= settings.MJPEG_MAX_CLIENTS:
        return fail("too_many_streams", "Too many preview clients.", 429)
    response = StreamingHttpResponse(_frames(user.id),
                                     content_type="multipart/x-mixed-replace; boundary=frame")
    response["Cache-Control"] = "no-store"
    return response
