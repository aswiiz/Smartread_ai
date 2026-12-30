"""Checks the Gemini key and model:  python check_gemini.py"""
import os
import time

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "project.settings")
import django

django.setup()
from app.services.ai import gemini

if not gemini.enabled():
    raise SystemExit("Set GEMINI_ENABLED=True and GEMINI_API_KEY in .env")
model = gemini.setting("GEMINI_MODEL", "gemini-3.5-flash-lite")
start = time.time()
try:
    gemini.request("Computr Enginering", "en", model)
    print(f"OK: {model} answered in {time.time() - start:.1f} s")
except Exception as exc:
    print(f"FAILED: {type(exc).__name__} {getattr(exc, 'code', '')}")
