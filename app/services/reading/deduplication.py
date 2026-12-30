from collections import deque
from difflib import SequenceMatcher
from threading import Lock
from ..config import DedupConfig
from .page_signatures import make_signature

def compare(a, b, cfg):
    visual = bin(a.visual ^ b.visual).count("1")
    text = SequenceMatcher(None, a.text, b.text, autojunk=False).ratio() if a.text and b.text else None
    if text is None:
        dup = visual <= cfg.visual_only
    elif a.numbers != b.numbers and visual > cfg.visual_only:
        dup = False  # similar prose, different page/exercise numbers
    else:
        dup = text >= cfg.strong_text or (text >= cfg.weak_text and visual <= cfg.visual_near)
    return {"duplicate": dup, "text_similarity": text, "visual_distance": visual}

class PageHistory:
    def __init__(self, config=None):
        self.config = config or DedupConfig()
        self._sessions, self._lock = {}, Lock()

    def check_and_add(self, frame, text, session_id="default"):
        sig = make_signature(frame, text)
        with self._lock:
            hist = self._sessions.setdefault(session_id, deque(maxlen=self.config.history_size))
            for old in reversed(hist):
                r = compare(sig, old, self.config)
                if r["duplicate"]:
                    return r
            hist.append(sig)
        return {"duplicate": False, "text_similarity": None, "visual_distance": None}

    def clear(self, session_id="default"):
        with self._lock:
            self._sessions.pop(session_id, None)
