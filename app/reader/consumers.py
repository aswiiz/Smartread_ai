import asyncio
import json

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer

from app.accounts.models import get_default_user
from app.camera.manager import get_camera
from app.reading_sessions.models import ReadingSession
from . import hub, manager
from .http import ReaderError

CONTROLS = {"start_reading": manager.start, "stop_reading": manager.stop,
            "pause_reading": lambda u: manager.pause(u, True),
            "resume_reading": lambda u: manager.pause(u, False)}
SETTERS = {"set_language": "language", "set_speed": "speed", "set_volume": "volume"}


def handle(user, message):
    if not isinstance(message, dict) or set(message) - {"event", "session_id", "data"}:
        raise ReaderError("invalid_message", "Bad message envelope.")
    event, sid, data = message.get("event"), message.get("session_id"), message.get("data", {})
    if not isinstance(event, str) or (event not in CONTROLS and event not in SETTERS):
        raise ReaderError("unsupported_event", "Unsupported event.")
    if not isinstance(data, dict):
        raise ReaderError("invalid_data", "data must be an object.")
    if sid is not None:
        if not isinstance(sid, str) or not ReadingSession.objects.filter(
                pk=sid, user=user, is_active=True).exists():
            raise ReaderError("invalid_session", "Unknown session.", 403)
    elif event != "start_reading":
        raise ReaderError("invalid_session", "session_id is required.")
    if event in CONTROLS:
        if data:
            raise ReaderError("invalid_data", "This event takes no data.")
        CONTROLS[event](user)
    else:
        key = SETTERS[event]
        if set(data) != {key}:
            raise ReaderError("invalid_data", f"data must be {{'{key}': value}}.")
        manager.set_preferences(user, data)


class ReaderConsumer(AsyncWebsocketConsumer):
    pump = None

    async def connect(self):
        self.user = self.scope.get("user")
        if not self.user or not self.user.is_authenticated:
            self.user = await database_sync_to_async(get_default_user)()
        await self.accept()
        self.loop, self.queue = asyncio.get_running_loop(), asyncio.Queue()
        hub.subscribe(self.user.id, self.loop, self.queue)
        self.pump = asyncio.create_task(self._pump())
        session = await database_sync_to_async(manager.active_session)(self.user.id)
        self.queue.put_nowait({"event": "camera_status", "session_id": session.id,
                               "data": get_camera().status()})
        self.queue.put_nowait({"event": "reading_status", "session_id": session.id,
                               "data": {"state": session.state}})

    async def disconnect(self, code):
        if self.pump:
            hub.unsubscribe(self.user.id, self.loop, self.queue)
            self.pump.cancel()

    async def _pump(self):
        while True:
            await self.send(text_data=json.dumps(await self.queue.get()))

    async def receive(self, text_data=None, bytes_data=None):
        try:
            if text_data is None or len(text_data) > 4096:
                raise ReaderError("invalid_message", "Send a small JSON text frame.")
            try:
                message = json.loads(text_data)
            except (ValueError, RecursionError):
                raise ReaderError("invalid_message", "Invalid JSON.")
            await database_sync_to_async(handle)(self.user, message)
        except ReaderError as exc:
            self.queue.put_nowait({"event": "error", "session_id": None,
                                   "data": {"code": exc.code, "message": exc.message}})
