"""Provision the initial techadmin superuser once from ADMIN_INITIAL_PASSWORD."""
import os
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Create the techadmin account once if it does not exist and ADMIN_INITIAL_PASSWORD is set."

    def handle(self, *args, **options):
        User = get_user_model()
        if User.objects.filter(username="techadmin").exists():
            self.stdout.write("techadmin already exists; leaving password unchanged.")
            return
        password = os.environ.get("ADMIN_INITIAL_PASSWORD", "").strip()
        if not password:
            self.stdout.write("ADMIN_INITIAL_PASSWORD is not set; skipping techadmin creation.")
            return
        User.objects.create_superuser(username="techadmin", email="", password=password)
        self.stdout.write("Created techadmin superuser.")
