from ..vision import VisionService
from ..vision.motion_detection import prepare, changed_fraction
from .deduplication import PageHistory

class PageTransitionDetector:
    """observe() each frame; on 'candidate' run OCR, then submit(). One per camera."""
    def __init__(self, vision=None, history=None):
        self.vision = vision or VisionService()
        self.history = history or PageHistory()
        self.rearm()

    def rearm(self):
        """Allow the current still page to be offered again (e.g. after OCR failure)."""
        self._armed, self._accepted = True, None
        self.vision.reset()

    def observe(self, frame, timestamp=None):
        s = self.vision.is_page_stable(frame, timestamp)
        if s["moved"]:
            self._armed = True
        if not s["stable"]:
            return "settling"
        if not self._armed:
            return "idle"
        self._armed = False
        if self._accepted is not None:
            cur = prepare(frame, self.vision.config)
            if changed_fraction(self._accepted, cur, self.vision.config.pixel_delta) \
                    <= self.history.config.unchanged_fraction:
                return "unchanged"
        return "candidate"

    def submit(self, frame, text, session_id="default"):
        r = self.history.check_and_add(frame, text, session_id)
        self._accepted = prepare(frame, self.vision.config)
        return {"success": True, "accepted": not r["duplicate"], **r, "error": None}
