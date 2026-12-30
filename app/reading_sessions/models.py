import uuid
from django.conf import settings
from django.db import models

STATES = ["idle", "camera_starting", "waiting_for_page", "checking_stability",
          "validating_image", "ocr_processing", "checking_duplicate", "speaking",
          "waiting_for_page_turn", "paused", "error", "stopped"]


def new_session_id():
    return f"session_{uuid.uuid4().hex}"


class ReadingSession(models.Model):
    id = models.CharField(primary_key=True, max_length=40, default=new_session_id, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             related_name="reading_sessions")
    state = models.CharField(max_length=30, choices=[(s, s) for s in STATES], default="idle")
    page_number = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["user"], condition=models.Q(is_active=True), name="one_active_session_per_user")]
