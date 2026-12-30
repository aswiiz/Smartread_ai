from django.conf import settings


def ai(request):
    """Lets every page show when the reading output is fake (mock mode)."""
    return {"ai_mode": settings.AI_MODE}
