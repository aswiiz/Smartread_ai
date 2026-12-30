import io, json, shutil, tempfile, threading, time, unittest, uuid, wave
from datetime import timedelta
from pathlib import Path
from unittest import mock

import cv2
import numpy as np
from asgiref.sync import async_to_sync, sync_to_async
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.contrib.auth.models import User
from django.contrib.sessions.backends.db import SessionStore
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, SimpleTestCase, TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from app.camera.manager import CameraBusy, CameraManager
from app.camera.tests import FakeCapture
from project.asgi import application
from app.reader import adapters, local_ai, manager, providers, speech
from app.reader.consumers import ReaderConsumer
from app.reader.models import AudioAsset
from app.reading_sessions.models import ReadingSession


TMP = Path(tempfile.mkdtemp())


@override_settings(AI_MODE="mock", MEDIA_ROOT=TMP)
class Base(TransactionTestCase):
    def setUp(self):
        self.cam = CameraManager(capture_factory=lambda i: FakeCapture(), lock_path=TMP / "lock")
        for target in ("app.camera.views.get_camera", "app.reader.manager.get_camera",
                       "app.reader.consumers.get_camera"):
            patcher = mock.patch(target, return_value=self.cam)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.a = User.objects.create_user("a", password="Str0ng-pass-123")
        self.b = User.objects.create_user("b", password="Str0ng-pass-123")
        self.client.force_login(self.a)
        self.other = Client()
        self.other.force_login(self.b)

    def tearDown(self):
        jobs = list(manager._jobs.values())
        for user in (self.a, self.b):
            manager.stop(user)
        for job in jobs:
            job.thread.join(3)
        self.cam.stop()
        shutil.rmtree(TMP / "private_audio", ignore_errors=True)


class HttpTests(Base):
    def test_login_and_register_removed(self):
        c = Client()
        self.assertEqual(c.get("/accounts/register/").status_code, 404)
        self.assertEqual(c.get("/accounts/login/").status_code, 404)

    def test_api_routes_work_without_login(self):
        anon = Client()
        for url in ["/api/camera/status/", "/api/sessions/current/",
                    "/api/voices/", "/api/preferences/"]:
            self.assertEqual(anon.get(url).status_code, 200, url)

    def test_csrf_enforced(self):
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.a)
        self.assertEqual(c.post("/api/reader/start/").status_code, 403)

    def test_camera_and_reader_controls(self):
        self.assertEqual(self.client.get("/api/camera/status/").status_code, 200)
        self.assertEqual(self.client.get("/camera/stream/").status_code, 409)
        self.assertEqual(self.client.post("/api/camera/start/").status_code, 202)
        for _ in range(3):
            self.assertEqual(self.client.get("/camera/stream/").status_code, 200)
        self.assertEqual(self.client.post("/api/reader/start/").status_code, 202)
        self.assertEqual(self.other.post("/api/reader/start/").status_code, 409)
        self.assertEqual(self.other.post("/api/camera/stop/").status_code, 409)
        self.assertEqual(self.client.post("/api/reader/pause/").json()["data"]["state"], "paused")
        self.assertEqual(self.client.post("/api/reader/resume/").status_code, 200)
        self.assertEqual(self.client.post("/api/reader/stop/").status_code, 200)
        self.assertEqual(self.client.post("/api/camera/stop/").status_code, 200)
        self.assertEqual(self.client.post("/api/reader/pause/").status_code, 409)

    def read_text(self):
        r = self.client.post("/api/reader/text/", {"text": "hello"}, content_type="application/json")
        self.assertEqual(r.status_code, 202)
        for _ in range(100):
            if AudioAsset.objects.exists():
                return AudioAsset.objects.get()
            time.sleep(0.05)
        self.fail("no audio")

    def test_audio_access_and_expiry(self):
        asset = self.read_text()
        url = f"/api/audio/{asset.token}/"
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.other.get(url).status_code, 404)
        AudioAsset.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_session_isolation(self):
        self.read_text()
        self.assertIsNone(self.other.get("/api/sessions/current/").json()["data"]["session"])

    def test_upload_and_validation(self):
        bad = SimpleUploadedFile("x.jpg", b"not an image", content_type="image/jpeg")
        self.assertEqual(self.client.post("/api/reader/upload/", {"image": bad}).status_code, 415)
        import cv2, numpy as np
        png = cv2.imencode(".png", np.zeros((10, 10, 3), np.uint8))[1].tobytes()
        good = SimpleUploadedFile("x.png", png)
        self.assertEqual(self.client.post("/api/reader/upload/", {"image": good}).status_code, 202)

    @override_settings(SARVAM_API_KEY="test", SARVAM_DAILY_CHAR_LIMIT=5, BASE_DIR=TMP)
    def test_sarvam_daily_limit(self):
        (TMP / ".sarvam_usage.json").unlink(missing_ok=True)
        speech._spend_sarvam(5)
        self.assertRaises(speech.SpeechError, speech._spend_sarvam, 1)

    def test_voice_mismatch(self):
        r = self.client.post("/api/preferences/", {"voices": {"ml": "hi-IN-SwaraNeural"}},
                             content_type="application/json")
        self.assertEqual(r.status_code, 400)

    def test_ai_failure_sets_error_state(self):
        with mock.patch("app.reader.adapters.generate_audio", side_effect=TimeoutError):
            self.client.post("/api/reader/text/", {"text": "hi"}, content_type="application/json")
            for _ in range(100):
                if ReadingSession.objects.filter(state="error").exists():
                    return
                time.sleep(0.05)
        self.fail("error state not set")

    @override_settings(AI_MODE="cloud", TTS_OFFLINE_FALLBACK=False, TTS_PROVIDERS=["edge-tts"])
    def test_online_failure_without_fallback(self):
        with mock.patch.object(speech, "_live_voices", return_value=None), \
                mock.patch.object(speech, "_edge", side_effect=TimeoutError):
            self.assertRaises(speech.SpeechError, speech.synthesize, "x", "ml", 1.0)


class SocketTests(Base):
    def socket(self, user):
        ws = WebsocketCommunicator(ReaderConsumer.as_asgi(), "/ws/reader/")
        ws.scope["user"] = user
        return ws

    def test_anonymous_connects_as_default_user(self):
        from django.contrib.auth.models import AnonymousUser

        async def run():
            comm = self.socket(AnonymousUser())
            connected, _ = await comm.connect()
            self.assertTrue(connected)
            await comm.disconnect()
        async_to_sync(run)()

    def test_validation_and_ownership(self):
        foreign = ReadingSession.objects.create(user=self.b)

        async def run():
            ws = self.socket(self.a)
            await ws.connect()
            await ws.receive_json_from()
            await ws.receive_json_from()
            for payload, code in [({"event": "explode"}, "unsupported_event"),
                                  ({"event": "stop_reading", "session_id": foreign.id}, "invalid_session")]:
                await ws.send_json_to(payload)
                self.assertEqual((await ws.receive_json_from())["data"]["code"], code)
            await ws.send_to(text_data="{bad")
            self.assertEqual((await ws.receive_json_from())["data"]["code"], "invalid_message")
            await ws.disconnect()
        async_to_sync(run)()


class OCRTests(unittest.TestCase):
    def run_ocr(self, keys, *responses):
        replies = [mock.Mock(status_code=s, json=mock.Mock(return_value=b)) for s, b in responses]
        with mock.patch.object(providers.requests, "post", side_effect=replies):
            return providers.cloud_ocr(b"x", "en", ["gemini", "openai", "huggingface"], keys,
                                       {k: "m" for k in providers.CLIENTS}, 5)

    def test_falls_back(self):
        body = {"status": "completed", "output": [
            {"type": "message", "content": [{"type": "output_text", "text": "Hello"}]}]}
        result = self.run_ocr({"gemini": "a", "openai": "b"}, (429, {}), (200, body))
        self.assertEqual((result["provider"], result["text"]), ("openai", "Hello"))

    def test_gemini(self):
        body = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "Hi"}]}}]}
        self.assertEqual(self.run_ocr({"gemini": "a"}, (200, body))["text"], "Hi")

    def test_huggingface_no_text(self):
        body = {"choices": [{"message": {"content": "NO_TEXT"}}]}
        self.assertEqual(self.run_ocr({"huggingface": "a"}, (200, body))["text"], "")

    def test_no_keys(self):
        self.assertRaises(providers.ProviderError, self.run_ocr, {})


if __name__ == "__main__":
    unittest.main()


def page(lines, paper=232, height=720, width=900):
    """A synthetic printed page: off-white paper with dense dark text (realistic contrast)."""
    img = np.full((height, width, 3), paper, np.uint8)
    for i, line in enumerate(lines):
        cv2.putText(img, line, (30, 70 + i * 48), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (25, 25, 25), 2,
                    cv2.LINE_AA)
    return img


PAGE_A = page(["The water cycle has four main stages.", "Evaporation lifts water into the air.",
               "Condensation forms clouds high above.", "Precipitation returns water to the ground.",
               "Collection gathers it in rivers and seas.", "The cycle then begins again each day."])
PAGE_B = page(["Photosynthesis needs light, water and carbon dioxide.", "Plants release oxygen as a result.",
               "Chlorophyll absorbs red and blue light.", "Glucose is stored as starch in the leaves.",
               "This process happens inside the chloroplast.", "Most life on Earth depends on it."])


def wav_bytes(seconds=0.2, rate=8000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(seconds * rate))
    return buf.getvalue()


class FakeOCR:
    """Matches OCRService.extract_text's return dict."""
    def __init__(self, result):
        self.result = result

    def extract_text(self, image, language="en"):
        return {"success": self.result.get("success", True), "text": self.result.get("text", ""),
                "language": language, "confidence": 0.9, "engine": "fake",
                "error": self.result.get("error")}


class FakeTTS:
    """Matches TTSService.generate_audio's return dict and writes a real temp file."""
    def __init__(self, out_dir, fail=False):
        self.out_dir, self.fail, self.calls = Path(out_dir), fail, 0

    def generate_audio(self, text, language="en", speed=1.0, voice_id=None, _fallback=True):
        self.calls += 1
        if self.fail:
            return {"success": False, "audio_path": None, "language": language, "provider": None,
                    "voice_id": voice_id, "error": "edge-tts: network down"}
        path = self.out_dir / f"audio_{self.calls}.wav"
        path.write_bytes(wav_bytes())
        return {"success": True, "audio_path": str(path), "language": language,
                "provider": "fake-tts", "voice_id": "fake-voice", "error": None}


class CameraTrackerTests(SimpleTestCase):
    """The page tracker is what decides when OCR may run."""

    def setUp(self):
        self.tracker = local_ai.new_tracker()
        self.t = 1000.0

    def feed(self, frame, seconds, step=0.2):
        """Feeds the same frame for `seconds` and returns every verdict."""
        verdicts = []
        end = self.t + seconds
        while self.t < end:
            verdicts.append(self.tracker.observe(frame, timestamp=self.t))
            self.t += step
        return verdicts

    def test_still_page_becomes_one_candidate_only_after_stability(self):
        verdicts = self.feed(PAGE_A, 4.0)
        self.assertEqual(verdicts.count("candidate"), 1)
        self.assertNotIn("candidate", verdicts[:10])  # none before ~3 seconds of stillness

    def test_moving_frames_never_become_candidates(self):
        moving = [np.roll(PAGE_A, shift=i * 40, axis=1) for i in range(40)]
        verdicts = []
        for i, frame in enumerate(moving):
            verdicts.append(self.tracker.observe(frame, timestamp=self.t + i * 0.2))
        self.assertNotIn("candidate", verdicts)

    def test_same_page_is_not_offered_again_after_submit(self):
        self.feed(PAGE_A, 4.0)
        self.assertTrue(self.tracker.submit(PAGE_A, "The water cycle has four main stages.",
                                            "sess-1")["accepted"])
        self.assertEqual(self.feed(PAGE_A, 6.0).count("candidate"), 0)

    def test_restarted_tracker_with_same_history_does_not_reread(self):
        session = "sess-restart"
        self.feed(PAGE_A, 4.0)
        self.assertTrue(self.tracker.submit(PAGE_A, "The water cycle has four main stages.",
                                            session)["accepted"])
        fresh = local_ai.new_tracker()  # e.g. after Stop and Start
        verdicts, t = [], self.t
        for _ in range(25):
            verdicts.append(fresh.observe(PAGE_A, timestamp=t))
            t += 0.2
        self.assertIn("candidate", verdicts)  # the new tracker does offer the page...
        self.assertFalse(fresh.submit(PAGE_A, "The water cycle has four main stages.",
                                      session)["accepted"])  # ...but history rejects it

    def test_page_turn_produces_a_new_candidate(self):
        self.feed(PAGE_A, 4.0)
        self.tracker.submit(PAGE_A, "The water cycle has four main stages.", "sess-turn")
        self.assertIn("candidate", self.feed(PAGE_B, 5.0))

    def test_blurry_frame_fails_quality_check(self):
        blurry = cv2.GaussianBlur(PAGE_A, (0, 0), 6)
        sharp, _ = local_ai.page_quality(self.tracker, blurry)
        self.assertFalse(sharp)
        sharp, _ = local_ai.page_quality(self.tracker, PAGE_A)
        self.assertTrue(sharp)

    def test_dark_frame_fails_brightness_check(self):
        dark = np.full((720, 900, 3), 10, np.uint8)
        _, bright = local_ai.page_quality(self.tracker, dark)
        self.assertFalse(bright)


class BridgeContractTests(SimpleTestCase):
    """The bridge reads the engine's dict results correctly and never leaks errors."""

    def test_ocr_success_returns_text(self):
        with mock.patch.object(local_ai, "_ocr", FakeOCR({"text": "Hello"})):
            r = local_ai.ocr_text(PAGE_A, "en")
        self.assertEqual(r["text"], "Hello")
        self.assertEqual(r["provider"], "fake")

    def test_ocr_no_text_returns_empty_string(self):
        with mock.patch.object(local_ai, "_ocr", FakeOCR({"success": False, "text": "",
                                                         "error": "no_text_found"})):
            self.assertEqual(local_ai.ocr_text(PAGE_A, "en")["text"], "")

    def test_ocr_missing_language_pack_gives_clear_message_without_paths(self):
        with mock.patch.object(local_ai, "_ocr", FakeOCR({"success": False,
                                                         "error": "no_engine_installed_for: ml"})):
            with self.assertRaises(speech.SpeechError) as ctx:
                local_ai.ocr_text(PAGE_A, "ml")
        self.assertIn("No text recogniser", str(ctx.exception))
        self.assertNotIn("/", str(ctx.exception))

    def test_tts_failure_is_reported_without_engine_internals(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(local_ai, "_tts", FakeTTS(tmp, fail=True)):
                with self.assertRaises(speech.SpeechError) as ctx:
                    local_ai.speak("Hello there.", "en", 1.0)
        self.assertNotIn("network down", str(ctx.exception))

    def test_tts_success_returns_bytes_and_deletes_temp_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = FakeTTS(tmp)
            with mock.patch.object(local_ai, "_tts", fake):
                data, kind, seconds, provider, voice = local_ai.speak("Hello there.", "en", 1.0)
            self.assertEqual(kind, "audio/wav")
            self.assertTrue(data.startswith(b"RIFF"))
            self.assertEqual(provider, "fake-tts")
            self.assertEqual(list(Path(tmp).glob("audio_*")), [])  # temp file removed


class WavJoinTests(SimpleTestCase):
    def test_chunked_wav_is_joined_into_one_valid_file(self):
        joined, kind = speech._join([(wav_bytes(0.5), "audio/wav", 0.5, "v"),
                                     (wav_bytes(0.25), "audio/wav", 0.25, "v")])
        with wave.open(io.BytesIO(joined)) as w:
            self.assertAlmostEqual(w.getnframes() / w.getframerate(), 0.75, places=2)
        self.assertEqual(kind, "audio/wav")

    def test_mp3_chunks_are_concatenated(self):
        joined, kind = speech._join([(b"ID3aaa", "audio/mpeg", 1, "v"), (b"ID3bbb", "audio/mpeg", 1, "v")])
        self.assertEqual(joined, b"ID3aaaID3bbb")
        self.assertEqual(kind, "audio/mpeg")


class CameraLoopTests(TransactionTestCase):
    """Drives the real Job.camera_loop with a fake camera. Checks OCR calls and events."""

    class FakeCamera:
        def __init__(self, user_id):
            self.owner, self.frame, self.user_id = user_id, None, user_id

        def status(self):
            return {"state": "connected", "connected": True, "error": None, "in_use": True}

        def get_frame(self):
            return (None, 0) if self.frame is None else (self.frame.copy(), 1)

    def setUp(self):
        from app.reading_sessions.models import ReadingSession
        self.user = get_user_model().objects.create_user("loop-user", password="x-not-used-9!")
        self.session = ReadingSession.objects.create(user=self.user)

    def run_loop(self, script, seconds_per_page=5.5):
        """script: list of frames shown in order, each for seconds_per_page."""
        cam = self.FakeCamera(user_id=self.user.id)
        events, ocr_texts = [], []
        pref = mock.Mock(language="en", speed=1.0, volume=1.0, voices={})
        pref.voices = {}

        def publish(user_id, event, session_id, data):
            events.append((event, data))

        def fake_ocr(image, language):
            ocr_texts.append(image)
            # The loop passes a copy, so identify the page by pixels, not identity.
            text = ("The water cycle has four main stages." if np.array_equal(image, PAGE_A)
                    else "Photosynthesis needs light, water and carbon dioxide.")
            return {"text": text, "language": language, "confidence": 0.9, "provider": "fake"}

        job = manager.Job(user_id=self.user.id, session_id=self.session.id, kind="camera")
        with mock.patch.object(manager, "get_camera", return_value=cam), \
             mock.patch.object(manager.hub, "publish", side_effect=publish), \
             mock.patch.object(manager.Job, "write_state", lambda self, state: None), \
             mock.patch.object(manager, "preference", return_value=pref), \
             mock.patch.object(manager.audio, "save", return_value="/api/audio/test/"), \
             mock.patch.object(adapters, "extract_text", side_effect=fake_ocr), \
             override_settings(AI_MODE="mock", AI_TIMEOUT=5):
            def target():
                try:
                    job.camera_loop()
                except manager.Cancelled:
                    pass  # the normal way a Stop ends the loop
            worker = threading.Thread(target=target, daemon=True)
            worker.start()
            for frame in script:
                cam.frame = frame
                time.sleep(seconds_per_page)
            cam.frame = None
            cam.owner = None  # ends the loop, as Stop does
            job.stopped.set()
            worker.join(timeout=10)
        return events, ocr_texts

    def test_two_pages_read_once_each_and_no_repeats(self):
        # Page A held, then page B held for two spans. The second B span must not re-read.
        events, ocr_calls = self.run_loop([PAGE_A, PAGE_B, PAGE_B])
        pages = [d["page_number"] for e, d in events if e == "page_changed"]
        self.assertEqual(pages, [1, 2])
        self.assertEqual(len(ocr_calls), 2, "OCR must run once per new page, not per frame")
        self.assertTrue(any(e == "audio_ready" for e, _ in events))

    def test_quality_hint_is_sent_to_the_frontend_field(self):
        blurry = cv2.GaussianBlur(PAGE_A, (0, 0), 6)
        events, _ = self.run_loop([blurry])
        hints = [d for e, d in events if e == "image_quality"]
        self.assertTrue(hints)
        self.assertIn("message", hints[0])
        self.assertIn("blurry", hints[0]["message"].lower())


@unittest.skipUnless(shutil.which("tesseract"), "Tesseract is not installed")
class RealEngineTests(SimpleTestCase):
    """Uses the real OCR engine (English only; no network, no models)."""

    def test_real_tesseract_reads_a_synthetic_page(self):
        two_blocks = page(["The water cycle has four main stages.", "Evaporation lifts water into the air.",
                           "", "", "Condensation forms clouds high above.", "Precipitation returns water."])
        with override_settings(AI_MODE="local"):
            r = local_ai.ocr_text(two_blocks, "en")
        self.assertIn("water cycle", r["text"].lower())
        self.assertIn("evaporation", r["text"].lower())
        self.assertIn("\n\n", r["text"])  # the paragraph break survives

    def test_missing_voice_service_fails_cleanly_without_network(self):
        with override_settings(AI_MODE="local"):
            with self.assertRaises(speech.SpeechError) as ctx:
                local_ai.speak("The water cycle has four main stages.", "en", 1.0)
        self.assertEqual(str(ctx.exception), "No local voice is working for this language right now.")


ORIGIN = (b"origin", b"http://127.0.0.1:8000")


def login_cookie(user):
    """Creates a real session row and returns a Cookie header value for it."""
    store = SessionStore()
    store["_auth_user_id"] = str(user.pk)
    store["_auth_user_backend"] = "django.contrib.auth.backends.ModelBackend"
    store["_auth_user_hash"] = user.get_session_auth_hash()
    store.create()
    return f"sessionid={store.session_key}".encode()


@override_settings(AI_MODE="mock")
class ReaderSocketTests(TransactionTestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("ws-user", password="x-not-used-9!")

    async def connect(self, cookie=None):
        headers = [ORIGIN] + ([(b"cookie", cookie)] if cookie else [])
        comm = WebsocketCommunicator(application, "/ws/reader/", headers=headers)
        return comm, await comm.connect()

    async def test_anonymous_connection_succeeds(self):
        comm, (connected, _) = await self.connect()
        self.assertTrue(connected)
        await comm.disconnect()

    async def test_wrong_origin_is_refused(self):
        cookie = await sync_to_async(login_cookie)(self.user)
        comm = WebsocketCommunicator(application, "/ws/reader/",
                                     headers=[(b"origin", b"https://evil.example"), (b"cookie", cookie)])
        connected, _ = await comm.connect()
        self.assertFalse(connected)

    async def test_authenticated_client_gets_status_events(self):
        cookie = await sync_to_async(login_cookie)(self.user)
        comm, (connected, _) = await self.connect(cookie)
        self.assertTrue(connected)
        events = {}
        for _ in range(2):
            msg = json.loads(await comm.receive_from(timeout=5))
            events[msg["event"]] = msg
        self.assertIn("camera_status", events)
        self.assertIn("reading_status", events)
        self.assertIn("state", events["reading_status"]["data"])
        self.assertIn("connected", events["camera_status"]["data"])
        await comm.disconnect()

    async def test_invalid_envelope_returns_error_event(self):
        cookie = await sync_to_async(login_cookie)(self.user)
        comm, _ = await self.connect(cookie)
        await comm.receive_from(timeout=5)
        await comm.receive_from(timeout=5)
        await comm.send_to(text_data=json.dumps({"event": "no_such_event", "session_id": None, "data": {}}))
        msg = json.loads(await comm.receive_from(timeout=5))
        self.assertEqual(msg["event"], "error")
        self.assertEqual(msg["data"]["code"], "unsupported_event")
        await comm.disconnect()

    async def test_unknown_session_is_rejected(self):
        cookie = await sync_to_async(login_cookie)(self.user)
        comm, _ = await self.connect(cookie)
        await comm.receive_from(timeout=5)
        await comm.receive_from(timeout=5)
        await comm.send_to(text_data=json.dumps({"event": "set_speed", "session_id": "session_nope",
                                                 "data": {"speed": 1.2}}))
        msg = json.loads(await comm.receive_from(timeout=5))
        self.assertEqual(msg["data"]["code"], "invalid_session")
        await comm.disconnect()


class PageTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("page-user", password="Strong-pass-2026!")

    def test_home_page_renders_without_login(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Smart Read")
        self.assertContains(r, "camera-feed")

    @override_settings(AI_MODE="local")
    def test_voices_come_from_the_local_engine_in_local_mode(self):
        fake = [{"voice_id": "en-IN-NeerjaNeural", "language": "en", "locale": "en-IN",
                 "display_name": "Neerja", "provider": "edge-tts", "requires_internet": True,
                 "offline_available": False, "verified": False}]
        self.client.force_login(self.user)
        with mock.patch("app.reader.local_ai.voices", return_value=fake):
            r = self.client.get("/api/voices/")
        self.assertEqual(r.json()["data"]["voices"][0]["voice_id"], "en-IN-NeerjaNeural")

    # Endpoints the pages call, validation paths only (no background jobs started)
    def test_text_endpoint_rejects_empty_text(self):
        self.client.force_login(self.user)
        r = self.client.post("/api/reader/text/", data='{"text": "   "}', content_type="application/json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["error"]["code"], "invalid_text")

    def test_upload_endpoint_requires_a_file(self):
        self.client.force_login(self.user)
        r = self.client.post("/api/reader/upload/", {})
        self.assertEqual(r.json()["error"]["code"], "missing_file")

    def test_preferences_save_and_reject_bad_values(self):
        self.client.force_login(self.user)
        ok = self.client.post("/api/preferences/", data='{"language": "ml", "speed": 1.2, "volume": 0.8}',
                              content_type="application/json")
        self.assertEqual(ok.json()["data"]["language"], "ml")
        bad = self.client.post("/api/preferences/", data='{"speed": 9}', content_type="application/json")
        self.assertEqual(bad.json()["error"]["code"], "invalid_value")
