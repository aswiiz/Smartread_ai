from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from app.camera import views as camera
from app.reader import admin_views, pages, views as reader
from app.reading_sessions import views as sessions


def healthz(_request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("healthz/", healthz, name="healthz"),
    path("", pages.home, name="dashboard"),
    path("about/", pages.about, name="about"),
    path("faq/", pages.faq, name="faq"),
    path("settings/", pages.settings_page, name="settings"),
    path("owner", admin_views.dashboard, name="private_owner"),
    path("owner/", admin_views.dashboard, name="private_owner_slash"),
    path("owner/login/", admin_views.admin_login, name="private_owner_login"),
    path("owner/logout/", admin_views.admin_logout, name="private_owner_logout"),
    path("owner/api/overview/", admin_views.api_overview, name="private_owner_overview"),
    path("owner/api/logs/", admin_views.api_logs, name="private_owner_logs"),
    path("owner/api/config/", admin_views.api_config, name="private_owner_config"),
    path("django-admin/", admin.site.urls),
    path("reader/", reader.workspace, name="workspace"),
    path("reader/upload/", pages.upload, name="upload"),
    path("reader/text/", pages.text, name="text"),
    path("camera/stream/", camera.stream),
    path("api/camera/status/", camera.status),
    path("api/camera/start/", camera.start),
    path("api/camera/stop/", camera.stop),
    path("api/camera/frame/", camera.push_frame),
    path("api/reader/start/", reader.start),
    path("api/reader/stop/", reader.stop),
    path("api/reader/pause/", reader.pause),
    path("api/reader/resume/", reader.resume),
    path("api/reader/upload/", reader.upload),
    path("api/reader/text/", reader.text),
    path("api/sessions/current/", sessions.current),
    path("api/preferences/", reader.preferences),
    path("api/voices/", reader.voices),
    path("api/usage", reader.usage),
    path("api/usage/", reader.usage),
    path("api/audio/<uuid:token>/", reader.audio),
]
