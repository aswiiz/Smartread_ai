from django.urls import path
from app.reader.consumers import ReaderConsumer

websocket_urlpatterns = [path("ws/reader/", ReaderConsumer.as_asgi())]
