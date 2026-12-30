"""Provision and verify the techadmin superuser from ADMIN_INITIAL_PASSWORD."""
import os
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Ensure the techadmin superuser exists with active/staff/superuser permissions."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset-password",
            action="store_true",
            help="Explicitly update techadmin password from ADMIN_INITIAL_PASSWORD (for one-time manual recovery).",
        )

    def handle(self, *args, reset_password=False, **options):
        User = get_user_model()
        password = os.environ.get("ADMIN_INITIAL_PASSWORD", "").strip()
        force_env = os.environ.get("ADMIN_RESET_ON_DEPLOY", "").strip().lower() in ("1", "true", "yes")
        do_reset = bool(reset_password or force_env)
        user = User.objects.filter(username="techadmin").first()

        if user is not None:
            changed = []
            for field in ("is_active", "is_staff", "is_superuser"):
                if not getattr(user, field):
                    setattr(user, field, True)
                    changed.append(field)
            if do_reset or not user.has_usable_password():
                if password:
                    user.set_password(password)
                    changed.append("password")
                elif do_reset:
                    self.stdout.write("ADMIN_INITIAL_PASSWORD is not set; cannot reset password.")
            if changed:
                user.save(update_fields=changed)
                safe_fields = [f for f in changed if f != "password"]
                if "password" in changed:
                    safe_fields.append("password_updated")
                self.stdout.write(f"Updated techadmin ({', '.join(safe_fields)}).")
            else:
                self.stdout.write("techadmin already exists with valid permissions; leaving password unchanged.")
            return

        if not password:
            self.stdout.write("ADMIN_INITIAL_PASSWORD is not set; skipping techadmin creation.")
            return
        User.objects.create_superuser(username="techadmin", email="", password=password)
        self.stdout.write("Created techadmin superuser.")
