from typing import Any

from django.core.management.base import BaseCommand

from lantern.clients.duplicates import find_duplicates


class Command(BaseCommand):
    help = "Lists profiles that may be the same person, for someone to compare."

    def handle(self, *args: Any, **options: Any) -> None:
        self.stdout.write(f"{find_duplicates()} new pairs to compare.")
