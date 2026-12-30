from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

LANGUAGES = [("en", "English"), ("ml", "Malayalam"), ("hi", "Hindi")]


def get_default_user():
    """Return the shared local user when authentication is disabled."""
    User = get_user_model()
    user, _ = User.objects.get_or_create(username="default")
    return user


def get_active_user(request):
    """Return the authenticated user if present, otherwise the default local user."""
    user = getattr(request, "user", None)
    if user and user.is_authenticated:
        return user
    return get_default_user()


class UserPreference(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name="preference")
    language = models.CharField(max_length=2, choices=LANGUAGES, default="en")
    speed = models.FloatField(default=1.0, validators=[MinValueValidator(0.5), MaxValueValidator(2.0)])
    volume = models.FloatField(default=1.0, validators=[MinValueValidator(0.0), MaxValueValidator(1.0)])
    voices = models.JSONField(default=dict, blank=True)  # {language: voice_id}
    token_limit = models.PositiveIntegerField(null=True, blank=True)
