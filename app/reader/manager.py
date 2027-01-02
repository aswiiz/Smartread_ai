"""Owns the reading lifecycle. One job (thread) per user at most."""
import concurrent.futures
import logging
import os
import threading
import time

from django.conf import settings
from django.db import close_old_connections, transaction

from app.accounts.models import LANGUAGES, UserPreference
from app.camera.manager import CameraBusy, get_camera
from app.services.ai import gemini, voice_feedback
from app.services.ocr import layout_analyzer
from app.reading_sessions.models import ReadingSession
from . import adapters, audio, fast, hub, local_ai, providers, speech, telemetry
from .http import ReaderError
from .models import AudioAsset

log = logging.getLogger(__name__)
_jobs = {}
_lock = threading.RLock()
_pool = concurrent.futures.ThreadPoolExecutor(max_workers=8)


class Cancelled(Exception):
    pass


WAIT_STATES = {"settling": "checking_stability", "idle": "waiting_for_page",
               "unchanged": "waiting_for_page_turn"}
QUALITY_HINTS = {"blurry": "Image is blurry. Hold the book still and flat.",
                 "dark": "Lighting is poor. Adjust the light."}


def preference(user_id):
    return UserPreference.objects.get_or_create(user_id=user_id)[0]


def active_session(user_id):
    with transaction.atomic():
        return ReadingSession.objects.get_or_create(user_id=user_id, is_active=True)[0]


def serialize(s):
    p = preference(s.user_id)
    return {"session_id": s.id, "state": s.state, "page_number": s.page_number,
            "language": p.language, "speed": p.speed, "volume": p.volume}


class Job:
    def __init__(self, user_id, session_id, kind, payload=None):
        self.user_id, self.session_id, self.kind, self.payload = user_id, session_id, kind, payload
        self.phase = "idle"
        self.language = None  # language of the last page that was read
        self._last_page_number = None
        self._feedback_at = {}
        self.stopped, self.paused = threading.Event(), threading.Event()
        self.lock = threading.RLock()
        self.thread = threading.Thread(target=self.run, daemon=True)

    def emit(self, event, **data):
        with self.lock:
            if not self.stopped.is_set():
                hub.publish(self.user_id, event, self.session_id, data)

    def write_state(self, state):
        ReadingSession.objects.filter(pk=self.session_id, is_active=True).update(state=state)
        hub.publish(self.user_id, "reading_status", self.session_id,
                    {"state": state, "volume": preference(self.user_id).volume})

    def state(self, phase):
        with self.lock:
            self.check()
            if phase != self.phase:
                self.phase = phase
                if not self.paused.is_set():
                    self.write_state(phase)

    def check(self):
        if self.stopped.is_set():
            raise Cancelled

    def gate(self):
        while self.paused.is_set():
            self.check()
            time.sleep(0.1)
        self.check()

    def sleep(self, seconds):
        """Pause-aware wait."""
        while seconds > 0:
            self.gate()
            time.sleep(0.1)
            seconds -= 0.1

    def call(self, fn, *args, timeout):
        """Run blocking AI work with a deadline; stays responsive to stop."""
        future = _pool.submit(fn, *args)
        deadline = time.monotonic() + timeout
        while True:
            self.check()
            try:
                return future.result(timeout=0.1)
            except concurrent.futures.TimeoutError:
                if future.done():
                    raise
                if time.monotonic() > deadline:
                    future.cancel()
                    raise TimeoutError("AI service timed out")

    def read_image(self, image):
        self.state("ocr_processing")
        self.emit("ocr_started")
        pref_lang = preference(self.user_id).language
        first_lang = os.environ.get("FIRST_LANGUAGE") or pref_lang
        language = self.language or (first_lang if settings.AUTO_LANGUAGE else pref_lang)
        if settings.AI_MODE == "hybrid":
            # Trying the other languages is quicker than detecting the language first.
            others = [c for c in ("ml", "en", "hi") if c != language and c in settings.OCR_LANGUAGES]
            for code in [language] + (others if settings.AUTO_LANGUAGE else []):
                result = self.quick_read(image, code)
                if result:
                    return result
        if settings.AUTO_LANGUAGE and settings.AI_MODE == "hybrid":
            language = self.call(local_ai.detect_language, image, language, timeout=settings.OCR_TIMEOUT + 5)
        ocr_timeout = max(settings.OCR_TIMEOUT, settings.AI_TIMEOUT) * max(1, len(settings.OCR_PROVIDERS)) + 5
        t_ocr = time.monotonic()
        try:
            result = self.call(adapters.extract_text, image, language, timeout=ocr_timeout)
        except Exception as exc:
            telemetry.record_event(
                "ocr", "ocr_failed", level="error", language=language,
                message=f"OCR failed: {type(exc).__name__}",
                latency_ms=(time.monotonic() - t_ocr) * 1000, success=False,
            )
            raise
        if not result.get("text") and settings.AUTO_LANGUAGE and settings.AI_MODE == "hybrid":
            for alt in [c for c in ("ml", "en", "hi") if c != language and c in settings.OCR_LANGUAGES]:
                alt_res = self.call(adapters.extract_text, image, alt, timeout=ocr_timeout)
                if alt_res.get("text"):
                    result = alt_res
                    language = alt
                    break
        telemetry.record_event(
            "ocr", "ocr_completed", level="info",
            language=result.get("language") or language,
            provider=result.get("engine") or result.get("provider") or "",
            latency_ms=(time.monotonic() - t_ocr) * 1000,
            confidence=result.get("confidence"),
            success=bool(result.get("text")),
            metadata={"fallback_used": bool(result.get("fallback_used"))},
        )
        self.gate()
        self.language = language
        if settings.AUTO_LANGUAGE and language and pref_lang != language:
            UserPreference.objects.filter(user_id=self.user_id).update(language=language)
        return result

    def quick_read(self, image, language):
        """One fast pass. None means the page needs the slower, thorough methods."""
        try:
            text, confidence = self.call(fast.quick_ocr, image, language, timeout=settings.OCR_TIMEOUT + 5)
        except Cancelled:
            raise
        except Exception as exc:
            log.info("Quick OCR unavailable: %s", exc)
            return None
        if not fast.is_good(text, confidence, language):
            return None
        self.gate()
        self.language = language
        return {"text": text, "language": language, "confidence": round(confidence, 4),
                "provider": "local", "engine": "tesseract"}

    def speak(self, text, language=None):
        pref = preference(self.user_id)
        language = language or pref.language
        self.state("speaking")
        self.emit("tts_started")
        # One sentence group at a time: speech starts without waiting for the whole page,
        # and the next part is prepared while the current one plays.
        def make(part):
            return _pool.submit(adapters.generate_audio, part, language, pref.speed,
                                pref.voices.get(language))

        parts = fast.speech_parts(text) or [text]
        t_tts = time.monotonic()
        try:
            job = make(parts[0])
            for number, _ in enumerate(parts):
                data, kind, seconds, provider, voice = self.call(job.result, timeout=settings.TTS_TIMEOUT * 2)
                if number + 1 < len(parts):
                    job = make(parts[number + 1])
                self.gate()
                with self.lock:
                    self.check()
                    url = audio.save(self.user_id, self.session_id, data, kind)
                    self.emit("audio_ready", audio_url=url, language=language, provider=provider,
                              voice_id=voice, duration=round(seconds, 1))
                # The browser queues audio, so send the next part shortly before this one ends.
                self._playing_until = max(time.monotonic(), getattr(self, "_playing_until", 0)) + seconds
                self.sleep(max(0, self._playing_until - time.monotonic() - 2))
            telemetry.record_event(
                "tts", "tts_completed", level="info", language=language,
                provider=provider, latency_ms=(time.monotonic() - t_tts) * 1000, success=True,
            )
        except Cancelled:
            raise
        except Exception as exc:
            telemetry.record_event(
                "tts", "tts_failed", level="error", language=language,
                message=f"TTS failed: {type(exc).__name__}",
                latency_ms=(time.monotonic() - t_tts) * 1000, success=False,
            )
            raise

    def verify(self, result, frame=None):
        """Run layout analysis and optional Gemini verification with strict preservation."""
        lang = result.get("language") or self.language or "en"
        t_layout = time.monotonic()
        layout = None
        if frame is not None and settings.AI_MODE != "mock":
            try:
                layout = self.call(
                    lambda: layout_analyzer.analyze(frame, result["text"], language=lang, verify_visual=False),
                    timeout=15,
                )
            except Cancelled:
                raise
            except Exception as exc:
                log.warning("Layout analysis skipped (%s: %s)", type(exc).__name__, exc)
        layout_ms = round((time.monotonic() - t_layout) * 1000, 1)

        text_for_ai = layout["ordered_text"] if layout else result["text"]
        conf = result.get("confidence")
        if layout and layout.get("needs_ai_verification") and conf is not None:
            # Force Gemini check when layout/spacing/completeness flagged an issue.
            conf = min(conf, 0.5)

        t_ai = time.monotonic()
        checked = {
            "text": text_for_ai,
            "verified_text": text_for_ai,
            "speech_text": text_for_ai,
            "original_text": result["text"],
            "corrections": [],
            "uncertain": [],
            "warnings": [],
            "missing_text": False,
            "ai": "not_used",
        }
        if gemini.enabled() and telemetry.is_gemini_verification_enabled() and settings.AI_MODE != "mock":
            try:
                checked = self.call(gemini.improve, text_for_ai, lang, conf, timeout=60)
            except Cancelled:
                raise
            except Exception as exc:
                log.warning("Gemini verification skipped (%s: %s)", type(exc).__name__, exc)
                checked["ai"] = "unavailable"
                checked["warnings"] = ["ai_unavailable"]
        ai_ms = round((time.monotonic() - t_ai) * 1000, 1)

        out = {**result, **checked, "original_text": result["text"]}
        if layout:
            out["missing_text"] = bool(out.get("missing_text") or layout.get("incomplete_page"))
            out["layout"] = {
                "columns": layout["columns"],
                "spacing_issues": layout["spacing_issues"],
                "incomplete_page": layout["incomplete_page"],
            }
        out["timings_ms"] = {"layout": layout_ms, "gemini_verify": ai_ms}
        return out

    def next_page(self, result):
        session = ReadingSession.objects.get(pk=self.session_id)
        session.page_number += 1
        self._last_page_number = session.page_number
        ReadingSession.objects.filter(pk=session.pk).update(page_number=session.page_number)
        self.emit("page_changed", page_number=session.page_number)
        self.emit("ocr_result", page_number=session.page_number, **result)
        self.emit_feedback(
            "next_page",
            language=result.get("language") or self.language,
            page_number=session.page_number,
            snippet=result.get("text"),
            speak_audio=True,
            cooldown=0,
        )

    def emit_feedback(self, event, language=None, page_number=None, snippet=None,
                      reason=None, detail=None, speak_audio=False, cooldown=15):
        """Generate AI voice feedback and emit a voice_feedback event."""
        key = (event, reason)
        now = time.monotonic()
        if cooldown and now - self._feedback_at.get(key, -cooldown) < cooldown:
            return None
        self._feedback_at[key] = now

        pref = preference(self.user_id)
        lang = language or self.language or pref.language
        try:
            fb = self.call(
                lambda: voice_feedback.generate(
                    event, language=lang, page_number=page_number,
                    snippet=snippet, reason=reason, detail=detail,
                ),
                timeout=getattr(settings, "AI_FEEDBACK_TIMEOUT", 5.0) + 2,
            )
        except Cancelled:
            raise
        except Exception as exc:
            log.warning("Voice feedback fallback used for %s (%s)", event, type(exc).__name__)
            fb = {
                "text": voice_feedback.fallback_text(event, lang, page_number=page_number, reason=reason),
                "language": lang,
                "provider": "fallback",
                "cached": False,
            }
        payload = {
            "kind": event,
            "message": fb["text"],
            "language": fb["language"],
            "provider": fb["provider"],
        }
        if page_number is not None:
            payload["page_number"] = page_number
        if reason is not None:
            payload["reason"] = reason

        seconds = 0.0
        if speak_audio and getattr(settings, "AI_FEEDBACK_TTS", True) and settings.AI_MODE != "mock":
            try:
                data, kind, seconds, tts_provider, voice = self.call(
                    adapters.generate_audio, fb["text"], fb["language"],
                    pref.speed, pref.voices.get(fb["language"]),
                    timeout=settings.TTS_TIMEOUT,
                )
                self.gate()
                with self.lock:
                    self.check()
                    payload["audio_url"] = audio.save(self.user_id, self.session_id, data, kind)
                    payload["duration"] = round(seconds, 1)
                    payload["tts_provider"] = tts_provider
                    payload["voice_id"] = voice
            except Cancelled:
                raise
            except Exception as exc:
                log.debug("Feedback TTS unavailable (%s); browser voice will speak", exc)

        self.emit("voice_feedback", **payload)
        if payload.get("audio_url") and seconds > 0:
            self.sleep(seconds + 0.3)
        return fb

    def camera_loop(self):
        camera = get_camera()
        tracker = adapters.new_tracker()  # one per camera stream
        tracker.vision.config.stable_seconds = float(os.environ.get("HOLD_SECONDS") or 1.0)
        last_status = None
        while True:
            self.gate()
            status = camera.status()
            if status != last_status:
                self.emit("camera_status", **status)
                last_status = status
                if status.get("state") == "reconnecting":
                    self.emit_feedback("camera_disconnected", cooldown=30)
            if camera.owner != self.user_id:
                return
            frame, _ = camera.get_frame()
            if frame is None:
                self.state("camera_starting")
                self.sleep(0.5)
                continue
            verdict = tracker.observe(frame)  # settling | idle | unchanged | candidate
            if verdict != "candidate":
                self.state(WAIT_STATES[verdict])
                self.sleep(0.2)
                continue
            t_page = time.monotonic()
            self.state("validating_image")
            sharp, bright = adapters.page_quality(tracker, frame)
            hint = None if (sharp and bright) else QUALITY_HINTS["dark" if not bright else "blurry"]
            self.emit("image_quality", blurry=not sharp, brightness_ok=bright, message=hint)
            if not (sharp and bright):
                self.emit_feedback("poor_quality", reason="dark" if not bright else "blurry", cooldown=20)
                tracker.rearm()
                self.sleep(1)
                continue
            if settings.AI_MODE != "mock":
                issues = local_ai.page_issues(frame)
                if issues["heavy_shadow"] or issues["tilted"]:
                    reason = "shadow" if issues["heavy_shadow"] else "tilted"
                    msg = ("Heavy shadow detected. Adjust the light." if reason == "shadow"
                           else "Page is tilted. Please straighten the book.")
                    self.emit("image_quality", blurry=False, brightness_ok=not issues["heavy_shadow"],
                              tilted=issues["tilted"], message=msg)
                    self.emit_feedback("poor_quality", reason=reason, cooldown=20)
                    tracker.rearm()
                    self.sleep(1)
                    continue
            if not adapters.page_visible(frame)["detected"]:
                self.emit("capture_status", status="no_page")
                self.emit("error", code="no_page_detected",
                          message="No textbook page detected. Place the page flat under the camera.")
                self.emit_feedback("no_page", cooldown=20)
                tracker.rearm()
                self.sleep(1.5)
                continue
            self.emit("capture_status", status="captured")
            t_ocr = time.monotonic()
            try:
                result = self.read_image(frame)
            except Cancelled:
                raise
            except Exception as exc:
                self.report(exc)
                tracker.rearm()
                self.sleep(10)  # back off so a failing paid API is not hammered
                continue
            ocr_ms = round((time.monotonic() - t_ocr) * 1000, 1)
            if not result["text"]:
                self.emit("capture_status", status="no_text")
                self.emit_feedback("no_text", language=result.get("language"), cooldown=20)
                tracker.rearm()
                self.sleep(2)
                continue
            self.state("checking_duplicate")
            if not tracker.submit(frame, result["text"], self.session_id)["accepted"]:
                self.emit("capture_status", status="duplicate")
                telemetry.record_event("reading", "duplicate_page", level="info",
                                       language=result.get("language") or "")
                self.emit_feedback("duplicate", language=result.get("language"), cooldown=25)
                continue
            result = self.verify(result, frame=frame)
            result.setdefault("timings_ms", {})["ocr"] = ocr_ms
            self.next_page(result)
            t_tts = time.monotonic()
            try:
                self.speak(result.get("speech_text", result["text"]), result.get("language"))
            except Cancelled:
                raise
            except Exception as exc:
                self.report(exc)  # a voice failure must not stop the camera reading
                self.sleep(3)
                continue
            result["timings_ms"]["tts"] = round((time.monotonic() - t_tts) * 1000, 1)
            result["timings_ms"]["total"] = round((time.monotonic() - t_page) * 1000, 1)
            log.info("Pipeline timings (ms): %s", result["timings_ms"])
            if result.get("missing_text"):
                self.emit_feedback("missing_text", language=result.get("language"),
                                   speak_audio=True, cooldown=0)
            self.emit_feedback("page_finished", language=result.get("language"),
                               page_number=self._last_page_number, speak_audio=True, cooldown=0)

    def report(self, exc):
        log.exception("Reading error: %s: %s", type(exc).__name__, exc)
        self.state("error")
        if isinstance(exc, local_ai.OCRError):
            code, message = exc.code, str(exc)
        elif isinstance(exc, providers.ProviderError):
            code = "cloud_fallback_unavailable" if "no OCR API key" in str(exc) else "ocr_failed"
            message = (
                "Cloud OCR is not configured. Add an API key or enable a local OCR engine."
                if code == "cloud_fallback_unavailable"
                else f"Cloud OCR failed ({exc})."
            )
        elif isinstance(exc, speech.SpeechError):
            code, message = "processing_failed", str(exc)
        elif isinstance(exc, TimeoutError):
            code, message = "processing_timeout", "Processing timed out. Keep the page steady and try again."
        else:
            code, message = "processing_failed", f"Processing failed ({type(exc).__name__}). See server log."
        self.emit("error", code=code, message=message)

    def run(self):
        close_old_connections()
        final = "idle"
        with telemetry.user_context(self.user_id):
            try:
                if self.kind == "camera":
                    self.camera_loop()
                    final = "stopped"
                elif self.kind == "image":
                    result = self.read_image(self.payload)
                    if result["text"]:
                        self.next_page(result)
                        self.speak(result["text"], result.get("language"))
                    else:
                        self.emit("capture_status", status="no_text")
                else:
                    self.speak(self.payload)
                with self.lock:
                    self.check()
                    self.write_state(final)
            except Cancelled:
                pass
            except Exception as exc:
                try:
                    self.report(exc)
                except Cancelled:
                    pass
            finally:
                self.payload = None
                with _lock:
                    if _jobs.get(self.user_id) is self:
                        del _jobs[self.user_id]
                close_old_connections()


def _running(user_id):
    job = _jobs.get(user_id)
    return job if job and not job.stopped.is_set() else None


def _launch(user, kind, payload=None):
    session = active_session(user.id)
    job = _jobs[user.id] = Job(user.id, session.id, kind, payload)
    job.thread.start()
    return session


def start(user):
    with _lock:
        job = _running(user.id)
        if job:
            if job.kind == "camera":
                return serialize(active_session(user.id))
            raise ReaderError("busy", "Another reading task is running.", 409)
        try:
            get_camera().start(user.id)
        except CameraBusy as exc:
            raise ReaderError("camera_busy", str(exc), 409)
        return serialize(_launch(user, "camera"))


def submit(user, kind, payload):
    with _lock:
        if _running(user.id):
            raise ReaderError("busy", "Stop the current reading first.", 409)
        return serialize(_launch(user, kind, payload))


def stop(user, end_session=False):
    with _lock:
        job = _jobs.pop(user.id, None)
    if job:
        with job.lock:  # after this the worker can no longer write or emit
            job.stopped.set()
        if job.kind == "camera":
            get_camera().stop(user.id)
    session = ReadingSession.objects.filter(user=user, is_active=True).first()
    if not session:
        return None
    session.state = "stopped"
    session.is_active = not end_session
    session.save()
    if end_session:
        local_ai.history.clear(session.id)
    audio.remove(AudioAsset.objects.filter(session=session))
    data = serialize(session)
    hub.publish(user.id, "reading_status", session.id, {"state": "stopped", "volume": data["volume"]})
    return data


def pause(user, paused=True):
    with _lock:
        job = _running(user.id)
    if not job:
        raise ReaderError("not_reading", "Nothing is being read.", 409)
    with job.lock:
        job.paused.set() if paused else job.paused.clear()
        job.write_state("paused" if paused else job.phase)
    return serialize(active_session(user.id))


def set_preferences(user, changes):
    pref = preference(user.id)
    for key, value in changes.items():
        if key == "language" and isinstance(value, str) and value in dict(LANGUAGES):
            pref.language = value
        elif key in ("speed", "volume") and type(value) in (int, float) \
                and (0.5 <= value <= 2 if key == "speed" else 0 <= value <= 1):
            setattr(pref, key, float(value))
        elif key == "voices" and isinstance(value, dict):
            try:
                for language, voice in value.items():
                    speech.check_voice(language, voice)
            except (speech.SpeechError, TypeError) as exc:
                raise ReaderError("invalid_voice", str(exc))
            pref.voices = {**pref.voices, **value}
        else:
            raise ReaderError("invalid_value", f"Invalid value for {key}.")
    pref.save()
    with _lock:
        job = _running(user.id)
        if job and "language" in changes:
            job.language = pref.language
    return {"language": pref.language, "speed": pref.speed, "volume": pref.volume, "voices": pref.voices}


def on_logout(sender, request, user, **kwargs):
    if user:
        stop(user, end_session=True)
        camera = get_camera()
        if camera.owner == user.id:
            camera.stop(user.id)
