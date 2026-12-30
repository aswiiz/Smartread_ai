from django.apps import AppConfig


class ReaderConfig(AppConfig):
    name = "app.reader"

    def ready(self):
        from django.contrib.auth.signals import user_logged_out
        from .keep_alive import start_keep_alive
        from .manager import on_logout
        user_logged_out.connect(on_logout, dispatch_uid="reader_logout")
        start_keep_alive()
