"""Finds where reading fails. Close the server and the Windows Camera app, put a book
under the camera, then run:  .venv\\Scripts\\python diagnose.py
"""
import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "project.settings")
import django

django.setup()

import cv2
from django.conf import settings

from app.camera.manager import LOCK_PATH, find_camera, open_camera
from app.reader import local_ai
from app.services.ocr.language_support import resolve_tesseract_cmd

lines = []


def say(text):
    print(text)
    lines.append(str(text))


say(f"1. Tesseract: {resolve_tesseract_cmd(settings.TESSERACT_CMD) or 'NOT FOUND - install it'}")
say("2. Cameras that give a picture:")
for i in range(5):
    cap, how = open_camera(i, settings.CAMERA_WIDTH, settings.CAMERA_HEIGHT)
    if cap:
        try:
            _, frame = cap.read()
        finally:
            cap.release()
        if frame is not None:
            cv2.imwrite(f"camera_{i}.jpg", frame)
            say(f"   index {i}: {how} (saved camera_{i}.jpg)")

name = os.environ.get("CAMERA_NAME", "").strip()
try:
    index = find_camera(name) if name and os.name == "nt" else settings.CAMERA_INDEX
    cap, how = open_camera(index, settings.CAMERA_WIDTH, settings.CAMERA_HEIGHT, only_dshow=bool(name))
    say(f"3. Your setting uses camera {index}: {how or 'NO PICTURE'}")
    if cap:
        try:
            for _ in range(30):  # let focus and exposure settle
                _, frame = cap.read()
        finally:
            cap.release()
        cv2.imwrite("diagnose.jpg", frame)
        tracker = local_ai.new_tracker()
        say(f"4. Blur check: {tracker.vision.check_blur(frame)}")
        say(f"5. Light check: {tracker.vision.check_brightness(frame)}")
        say(f"6. Page check: {local_ai.page_visible(frame)}")
        language = local_ai.detect_language(frame, "en")
        result = local_ai.hybrid_ocr(frame, language)
        say(f"7. Confidence: {result.get('confidence')}")
        say(f"8. Text: {result.get('text') or 'NOTHING READ'}")
except Exception as exc:
    say(f"Problem: {exc}")

with open("diagnose.txt", "w", encoding="utf-8") as report:
    report.write("\n".join(lines))
say("Saved diagnose.txt and diagnose.jpg")
