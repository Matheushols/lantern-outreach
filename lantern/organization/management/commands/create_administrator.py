from getpass import getpass
from typing import Any

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError, CommandParser

from lantern.organization.models import OfficeRole, User


class Command(BaseCommand):
    help = "Creates the first administrator, who then creates everyone else."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("username")
        parser.add_argument("name")

    def handle(self, *args: Any, username: str, name: str, **options: Any) -> None:
        if User.objects.filter(username=username).exists():
            raise CommandError("This username is taken.")
        user = User(username=username, display_name=name, office_role=OfficeRole.ADMINISTRATOR)
        password = getpass("Password: ")
        try:
            validate_password(password, user)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from error
        user.set_password(password)
        user.save()
        self.stdout.write(f"Created {username}.")
