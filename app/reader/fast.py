"""The quick reading path, shared by reader.py and the browser version."""
import os
import re

import cv2
from django.conf import settings

from app.services.ocr.tesseract_engine import TesseractEngine

SCRIPTS = {"ml": ("\u0d00", "\u0d7f"), "hi": ("\u0900", "\u097f"), "en": ("A", "z")}
# Tesseract is quicker on one page when it does not split the work between threads.
os.environ.setdefault("OMP_THREAD_LIMIT", "1")
OCR_WIDTH = 1440  # about a third faster than 1920, with the same quality on a webcam page
engine = TesseractEngine(timeout=60, cmd=settings.TESSERACT_CMD)


def quick_ocr(image, language):
    """One Tesseract pass with one language: several times faster than the full pipeline."""
    if image.shape[1] > OCR_WIDTH:
        scale = OCR_WIDTH / image.shape[1]
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    text, confidence = engine.recognize(image, language)
    return text.strip(), confidence or 0.0


def is_meaningful_ocr(text, language):
    """Reject garbage fragments like 'Bs (a) (C) (MO) 9:1' even if Tesseract reports 50%+ conf."""
    if not text or not text.strip():
        return False
    low, high = SCRIPTS[language]
    if language == "en":
        script_chars = [c for c in text if c.isascii() and c.isalpha()]
    else:
        script_chars = [c for c in text if low <= c <= high]
    # Must have at least 15 real script letters (not just numbers/punctuation/option markers).
    if len(script_chars) < 15:
        return False
    # For English, reject pages that are mostly 1-2 char fragments / option labels like (a) (C) Bs.
    tokens = [re.sub(r"[^A-Za-z\u0900-\u097f\u0d00-\u0d7f]", "", t) for t in text.split()]
    words = [t for t in tokens if len(t) >= 2]
    if len(words) < 3:
        return False
    if language == "en":
        long_words = [w for w in words if len(w) >= 3]
        if len(long_words) < max(2, len(words) // 3):
            return False
    return True


def is_good(text, confidence, language):
    """True when the text is confident, meaningful, and really in that language's script."""
    if not is_meaningful_ocr(text, language):
        return False
    low, high = SCRIPTS[language]
    letters = [c for c in text if c.isalpha() or low <= c <= high]
    if not letters:
        return False
    return (confidence >= 0.80
            and sum(low <= c <= high for c in letters) / len(letters) > 0.6)


def speech_parts(text, limit=250):
    """Joins the printed lines and cuts at sentence ends, so speech flows and starts sooner."""
    parts = []
    for paragraph in re.split(r"\n\s*\n", text):
        current = ""
        for sentence in re.split(r"(?<=[.!?\u0964])\s+", " ".join(paragraph.split())):
            if current and len(current) + len(sentence) >= limit:
                parts.append(current)
                current = ""
            current = f"{current} {sentence}".strip()
        if current:
            parts.append(current)
    # A short first part, so that the voice starts quickly.
    if parts and len(parts[0]) > 100:
        cut = max(parts[0].rfind(mark, 30, 100) for mark in (", ", " "))
        if cut > 0:
            parts[0:1] = [parts[0][:cut + 1].strip(), parts[0][cut + 1:].strip()]
    return parts
