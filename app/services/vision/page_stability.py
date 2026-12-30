import time
from threading import Lock
from ..config import VisionConfig
from . import image_quality
from .motion_detection import prepare, changed_fraction

class VisionService:
    """Stateful: use one instance per camera stream."""
    def __init__(self, config=None):
        self.config = config or VisionConfig()
        self._lock = Lock()
        self.reset()

    def reset(self):
        self._prev = self._anchor = self._since = self._last_t = None

    def check_blur(self, frame):
        return image_quality.blur(frame, self.config)

    def check_brightness(self, frame):
        return image_quality.brightness(frame, self.config)

    def detect_motion(self, frame):
        """Compares with the previous frame given to THIS method."""
        cur = prepare(frame, self.config)
        with self._lock:
            prev, self._prev = self._prev, cur
        score = 0.0 if prev is None else changed_fraction(prev, cur, self.config.pixel_delta)
        return {"success": True, "motion": score > self.config.motion_fraction,
                "score": score, "has_reference": prev is not None, "error": None}

    def is_page_stable(self, frame, timestamp=None):
        """Call repeatedly (about 2-10 fps). Independent of detect_motion."""
        c, t = self.config, time.monotonic() if timestamp is None else timestamp
        cur = prepare(frame, c)
        with self._lock:
            # Comparing with the anchor (not the previous frame) also catches slow drift.
            moved = (self._anchor is None or t - self._last_t > c.max_gap_seconds
                     or changed_fraction(self._anchor, cur, c.pixel_delta) > c.motion_fraction)
            if moved:
                self._anchor, self._since = cur, t
            self._last_t = t
            held = t - self._since
        return {"success": True, "stable": held >= c.stable_seconds,
                "stable_for": held, "moved": moved, "error": None}
