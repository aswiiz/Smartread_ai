from datetime import timedelta
from django.conf import settings
from django.utils import timezone
from .models import AudioAsset


def directory():
    path = settings.MEDIA_ROOT / "private_audio"
    path.mkdir(parents=True, exist_ok=True)
    return path


def remove(queryset):
    for asset in list(queryset):
        try:
            (directory() / asset.filename).unlink(missing_ok=True)
        except OSError:  # file still being sent (Windows); retried on the next sweep
            continue
        asset.delete()


def cleanup_expired():
    remove(AudioAsset.objects.filter(expires_at__lte=timezone.now()))


def save(user_id, session_id, data, content_type):
    cleanup_expired()
    if len(data) > 20 * 1024 * 1024:
        raise ValueError("audio too large")
    asset = AudioAsset(user_id=user_id, session_id=session_id, content_type=content_type,
                       expires_at=timezone.now() + timedelta(seconds=settings.AUDIO_EXPIRY_SECONDS))
    asset.filename = f"{asset.token.hex}.{'wav' if content_type == 'audio/wav' else 'mp3'}"
    (directory() / asset.filename).write_bytes(data)
    asset.save()
    return f"/api/audio/{asset.token}/"
