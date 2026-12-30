from typing import Any

import pyotp
from django.core.management.base import BaseCommand, CommandParser


class Command(BaseCommand):
    help = "Does what an authenticator app does with the key printed by load_demo."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("key")

    def handle(self, *args: Any, key: str, **options: Any) -> None:
        self.stdout.write(pyotp.TOTP(key).now())
