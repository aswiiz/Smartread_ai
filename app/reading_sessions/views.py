from app.accounts.models import get_active_user
from app.reader.http import api, ok
from app.reader.manager import serialize
from .models import ReadingSession


@api("GET")
def current(request):
    s = ReadingSession.objects.filter(user=get_active_user(request), is_active=True).first()
    return ok({"session": serialize(s) if s else None})
