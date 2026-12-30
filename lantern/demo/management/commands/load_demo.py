import secrets
from datetime import timedelta
from typing import Any

import pyotp
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from lantern.demo.city import build, finish
from lantern.organization.models import Program, User


class Command(BaseCommand):
    help = "Fills an empty installation with fictional people, and prints how to sign in."

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        if User.objects.exists() or Program.objects.exists():
            raise CommandError(
                "There is data here already. The demonstration needs an empty installation."
            )
        passwords: dict[str, str] = {}

        def password_for(username: str) -> str:
            return passwords.setdefault(username, secrets.token_urlsafe(12))

        city = build(timezone.localdate() - timedelta(days=1), password_for)
        finish(city)

        secret = pyotp.random_base32()
        self.stdout.write("Fictional people were created. Sign in with:\n\n")
        for username, user in city.users.items():
            if user.needs_second_factor:
                user.set_second_factor(secret)
            role = ", ".join(sorted(user.roles)).replace("_", " ")
            self.stdout.write(f"  {username:<8}{passwords[username]:<20}{role}")
        self.stdout.write(
            "\nOffice roles also need a code of six digits. Get one with:\n\n"
            f"  docker compose exec web python manage.py code {secret}\n\n"
            "or add that key to an authenticator app. None of this is shown again."
        )
