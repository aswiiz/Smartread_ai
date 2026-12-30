import re, unicodedata
from dataclasses import dataclass
import cv2
import numpy as np
from ..vision.preprocessing import to_gray

def phash(frame):
    g = cv2.resize(to_gray(frame), (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    d = cv2.dct(g)[:8, :8]
    return sum(1 << i for i, b in enumerate((d > np.median(d)).ravel()) if b)

def canonical(text):
    """Comparison form. Keeps letters, combining marks and digits of every script."""
    t = unicodedata.normalize("NFKC", text or "").casefold()
    t = "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in t)
    return " ".join(t.split())

@dataclass(frozen=True)
class Signature:
    visual: int
    text: str
    numbers: tuple

def make_signature(frame, text):
    t = canonical(text)
    return Signature(phash(frame), t, tuple(re.findall(r"\d+", t)))
