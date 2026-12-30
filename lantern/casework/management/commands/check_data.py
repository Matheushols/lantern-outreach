from typing import Any

from cryptography.fernet import InvalidToken
from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from lantern.casework.models import CaseNote
from lantern.organization.encryption import decrypt
from lantern.organization.models import User


class Command(BaseCommand):
    help = "Checks that a database is complete and that the keys of this installation open it."

    def handle(self, *args: Any, **options: Any) -> None:
        executor = MigrationExecutor(connection)
        if executor.migration_plan(executor.loader.graph.leaf_nodes()):
            raise CommandError("The tables are from another version of Lantern. Run `migrate`.")

        for model in apps.get_models():
            if model.__module__.startswith("lantern."):
                name = model._meta.verbose_name
                self.stdout.write(f"{model._base_manager.count():>8}  {name}")

        notes = CaseNote.objects.filter(restricted=True).values_list("body", flat=True)
        factors = User.objects.exclude(second_factor="").values_list("second_factor", flat=True)
        try:
            for secret in [*notes, *factors]:
                decrypt(secret)
        except InvalidToken as error:
            raise CommandError(
                "NOTES_KEY does not open the restricted notes of this database."
            ) from error
        self.stdout.write(
            f"The key opens all {len(notes)} restricted notes and {len(factors)} second factors."
        )
