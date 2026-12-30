"""An empty database for each server of the browser tests."""

import os
import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ["DJANGO_SETTINGS_MODULE"] = "tests.settings"
SERVER = "postgres://lantern:test@127.0.0.1:55432"


def prepare(name: str) -> None:
    """Creates the database and starts Django. Models can only be imported after this."""
    os.environ["DATABASE_URL"] = f"{SERVER}/{name}"
    with psycopg.connect(f"{SERVER}/lantern", autocommit=True) as connection:
        connection.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
        connection.execute(f"CREATE DATABASE {name}")

    import django
    from django.core.management import call_command

    django.setup()
    call_command("migrate", verbosity=0)


def serve(port: int) -> None:
    from django.core.management import call_command

    call_command("runserver", f"127.0.0.1:{port}", "--noreload", "--insecure")
