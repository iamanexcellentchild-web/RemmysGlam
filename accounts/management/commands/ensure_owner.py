"""
Create the store owner's login from environment variables, if it doesn't exist yet.

    DJANGO_SUPERUSER_USERNAME   e.g. remmy
    DJANGO_SUPERUSER_EMAIL      used for "Forgot password?"
    DJANGO_SUPERUSER_PASSWORD   only read the first time

build.sh runs this on every deploy, because Render's free tier has no Shell for
`createsuperuser`. It is safe to repeat: an existing account is never changed,
so a password changed later on the website stays changed.
"""
import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create the owner (superuser) account from DJANGO_SUPERUSER_* variables if it doesn't exist."

    def handle(self, *args, **options):
        User = get_user_model()
        username = os.environ.get("DJANGO_SUPERUSER_USERNAME", "").strip()
        email = os.environ.get("DJANGO_SUPERUSER_EMAIL", "").strip().lower()
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD", "")

        if not username:
            self.stdout.write("Owner account: DJANGO_SUPERUSER_USERNAME not set, skipping.")
            return
        if User.objects.filter(username=username).exists():
            self.stdout.write(f"Owner account '{username}' already exists; leaving it unchanged.")
            return
        if not password:
            raise CommandError("Set DJANGO_SUPERUSER_PASSWORD to create the owner account.")
        try:
            validate_password(password, User(username=username, email=email))
        except ValidationError as error:
            raise CommandError("DJANGO_SUPERUSER_PASSWORD is too weak: " + " ".join(error.messages))

        User.objects.create_superuser(username=username, email=email, password=password)
        self.stdout.write(self.style.SUCCESS(f"Created owner account '{username}'."))
