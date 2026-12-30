from functools import wraps
from django.http import JsonResponse


class ReaderError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def ok(data=None, status=200):
    return JsonResponse({"ok": True, "data": data or {}}, status=status)


def fail(code, message, status=400):
    return JsonResponse({"ok": False, "error": {"code": code, "message": message}}, status=status)


def csrf_failure(request, reason=""):
    return fail("csrf_failed", "CSRF check failed.", 403)


def api(*methods):
    def wrap(view):
        @wraps(view)
        def inner(request, *args, **kwargs):
            if request.method not in methods:
                return fail("method_not_allowed", "Method not allowed.", 405)
            try:
                return view(request, *args, **kwargs)
            except ReaderError as exc:
                return fail(exc.code, exc.message, exc.status)
        return inner
    return wrap
