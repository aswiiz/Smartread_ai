import uuid
from django.conf import settings
from django.db import models


class AudioAsset(models.Model):
    token = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    session = models.ForeignKey("reading_sessions.ReadingSession", on_delete=models.CASCADE)
    filename = models.CharField(max_length=80)
    content_type = models.CharField(max_length=30)
    expires_at = models.DateTimeField()
