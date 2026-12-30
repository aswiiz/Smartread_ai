from django.core.management.base import BaseCommand
from app.reader.audio import cleanup_expired


class Command(BaseCommand):
    help = "Delete expired temporary audio."

    def handle(self, *args, **options):
        cleanup_expired()
