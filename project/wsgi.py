"""WSGI entry point. Use ASGI (project/asgi.py) for the reading WebSocket."""
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "project.settings")
application = get_wsgi_application()
