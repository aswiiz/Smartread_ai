"""Smart Read AI for a blind reader: one program, no browser, no key presses.

camera -> hold-still check -> page check -> OCR -> voice
"""
import io
import logging
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "project.settings")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import django

django.setup()

from django.conf import settings

from app.camera.manager import CameraBusy, get_camera
from app.reader import adapters, local_ai
from app.services.ai import gemini, voice_feedback
from app.services.ocr import layout_analyzer
from app.reader.fast import is_good, quick_ocr, speech_parts

log = logging.getLogger("smart_read")
USER = "desktop"
LANGUAGE_NAMES = {"en": "English", "ml": "Malayalam", "hi": "Hindi"}

# Runs in its own process: pyttsx3 often goes silent when one engine is reused on Windows.
OFFLINE_SPEECH = """
import sys, pyttsx3
language = sys.argv[1]
text = sys.stdin.buffer.read().decode("utf-8")
engine = pyttsx3.init()
names = {"en": ("english", "en-", "en_"), "ml": ("malayalam", "ml-in", "ml_in"),
         "hi": ("hindi", "hi-in", "hi_in")}[language]
match = [v for v in engine.getProperty("voices")
         if any(n in f"{v.id} {v.name} {v.languages}".lower() for n in names)]
if match:
    engine.setProperty("voice", match[0].id)
elif language != "en":
    sys.exit(2)
engine.say(text)
engine.runAndWait()
"""


def speak_offline(text, language="en"):
    """Voice built into the computer. Returns False if it could not speak."""
    print(text)
    try:
        run = subprocess.run([sys.executable, "-c", OFFLINE_SPEECH, language],
                             input=text.encode("utf-8"), timeout=600)
        return run.returncode == 0
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("Offline voice failed: %s", exc)
        return False


def play(data, content_type):
    import pygame

    pygame.mixer.init()  # opened each time, so a newly plugged speaker is used
    try:
        pygame.mixer.music.load(io.BytesIO(data), "wav" if content_type == "audio/wav" else "mp3")
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            time.sleep(0.1)
    finally:
        pygame.mixer.quit()


class Reader:
    def __init__(self, camera, say=speak_offline, player=play, clock=time.monotonic, sleep=time.sleep):
        self.camera, self.say, self.player = camera, say, player
        self.clock, self.sleep = clock, sleep
        self.tracker = adapters.new_tracker()
        self.tracker.vision.config.stable_seconds = float(os.environ.get("HOLD_SECONDS") or 1.0)
        self.language = os.environ.get("FIRST_LANGUAGE") or "ml"
        self.page_number = 0
        self._said = {}

    def prompt(self, message, every=30, language="en"):
        """Speaks an instruction, without repeating it all the time."""
        if self.clock() - self._said.get(message, -every) >= every:
            self.say(message, language)
            self._said[message] = self.clock()

    def feedback(self, event, language=None, page_number=None, snippet=None, reason=None, every=0):
        """Speaks AI-generated voice feedback (Gemini/OpenAI/Hugging Face) with offline fallback."""
        fb = voice_feedback.generate(
            event,
            language=language or self.language,
            page_number=page_number,
            snippet=snippet,
            reason=reason,
        )
        if every > 0:
            self.prompt(fb["text"], every=every, language=fb["language"])
        else:
            self.say(fb["text"], fb["language"])
        return fb

    def read_aloud(self, text, language):
        """Online voice first (most natural), then the computer's own voice."""
        speed = float(os.environ.get("READ_SPEED") or 1.0)
        pool = ThreadPoolExecutor(max_workers=2)
        try:
            # The following sentences are prepared while the current one is playing.
            parts = speech_parts(text)
            jobs = [pool.submit(adapters.generate_audio, part, language, speed, None) for part in parts]
            return all(self.read_part(part, language, job) for part, job in zip(parts, jobs))
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

    def read_part(self, text, language, job):
        try:
            data, kind, *_ = job.result()
            self.player(data, kind)
            return True
        except Exception as exc:
            log.warning("Online voice failed: %s", exc)
        if self.say(text, language) is False:
            self.say(f"I cannot speak {LANGUAGE_NAMES.get(language, language)} without the internet.")
            return False
        return True

    def recognise(self, frame):
        """Tries the last language first; slower methods run only if that fails."""
        others = [c for c in ("ml", "en", "hi") if c != self.language]
        # Trying the other languages is quicker than detecting the language first.
        for code in [self.language] + (others if settings.AUTO_LANGUAGE else []):
            text, confidence = quick_ocr(frame, code)
            if is_good(text, confidence, code):
                self.confidence = confidence
                return text, code
        language = self.language
        if settings.AUTO_LANGUAGE:
            language = local_ai.detect_language(frame, self.language)
        # Hard page (upside down, shadows): use the full pipeline.
        result = adapters.extract_text(frame, language)
        self.confidence = result.get("confidence")
        return result["text"], language

    def step(self):
        """Looks at one camera picture. Returns what happened."""
        frame, _ = self.camera.get_frame()
        if frame is None:
            if self.camera.status().get("state") == "reconnecting":
                self.feedback("camera_disconnected", every=30)
            return "no_camera"
        verdict = self.tracker.observe(frame)
        if verdict == "unchanged":
            self.feedback("duplicate", every=45)
        if verdict != "candidate":
            return verdict
        sharp, bright = adapters.page_quality(self.tracker, frame)
        if not (sharp and bright):
            self.feedback("poor_quality", reason="dark" if not bright else "blurry", every=30)
            self.tracker.rearm()
            return "poor_picture"
        if not adapters.page_visible(frame)["detected"]:
            self.feedback("no_page", every=30)
            self.tracker.rearm()
            return "no_page"
        notice = threading.Thread(target=self.feedback, args=("reading_started",))
        notice.start()  # recognition runs while this is being said
        try:
            text, language = self.recognise(frame)
        finally:
            notice.join()
        result = {"text": text}
        if not result["text"]:
            self.feedback("no_text", language=language, every=30)
            self.tracker.rearm()
            return "no_text"
        if not self.tracker.submit(frame, result["text"], USER)["accepted"]:
            self.feedback("duplicate", language=language, every=30)
            return "duplicate"
        self.language = language
        self.page_number += 1
        self.feedback("next_page", language=language, page_number=self.page_number, snippet=result["text"])
        layout = (
            layout_analyzer.analyze(frame, result["text"], language=language, verify_visual=False)
            if settings.AI_MODE != "mock"
            else {"ordered_text": result["text"], "incomplete_page": False, "needs_ai_verification": False}
        )
        conf = getattr(self, "confidence", None)
        if layout.get("needs_ai_verification") and conf is not None:
            conf = min(conf, 0.5)
        checked = gemini.improve(layout["ordered_text"], language, conf)
        if not self.read_aloud(checked["speech_text"], language):
            self.page_number -= 1
            self.tracker.rearm()
            self.tracker.history.clear(USER)  # not heard, so it must be read again
            return "no_voice"
        if checked["missing_text"] or layout.get("incomplete_page"):
            self.feedback("missing_text", language=language)
        self.feedback("page_finished", language=language, page_number=self.page_number)
        return "read"

    def run(self):
        self.feedback("ready", language=self.language)
        while True:
            try:
                self.camera.start(USER)  # does nothing while the camera is running
                outcome = self.step()
                if outcome in ("poor_picture", "no_page", "no_text", "no_voice"):
                    self.sleep(2)
                self.sleep(0.2)
            except CameraBusy:
                self.feedback("camera_busy", every=30)
                self.sleep(5)
            except Exception as exc:  # the reader must never stop on its own
                log.exception("Reading failed")
                if isinstance(exc, local_ai.OCRError):
                    self.prompt("Text reading is not set up correctly. Please ask for help.")
                else:
                    self.feedback("error", every=30)
                self.tracker.rearm()
                self.sleep(5)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=[logging.FileHandler(settings.BASE_DIR / "reader.log", encoding="utf-8")],
                        force=True)
    camera = get_camera()
    try:
        Reader(camera).run()
    except KeyboardInterrupt:
        pass
    finally:
        camera.stop()


if __name__ == "__main__":
    main()
