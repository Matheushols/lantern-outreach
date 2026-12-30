"""Starts Lantern for the browser tests, with a new database each time."""

import os
import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ["DJANGO_SETTINGS_MODULE"] = "tests.settings"
SERVER = "postgres://lantern:test@127.0.0.1:55432"
os.environ["DATABASE_URL"] = f"{SERVER}/lantern_browser"

with psycopg.connect(f"{SERVER}/lantern", autocommit=True) as connection:
    connection.execute("DROP DATABASE IF EXISTS lantern_browser WITH (FORCE)")
    connection.execute("CREATE DATABASE lantern_browser")

import django  # noqa: E402

django.setup()

from django.core.management import call_command  # noqa: E402
from django.utils import timezone  # noqa: E402

from lantern.organization.models import (  # noqa: E402
    Area,
    Membership,
    Partner,
    Program,
    Role,
    ServiceType,
    Shift,
    User,
)

call_command("migrate", verbosity=0)
program = Program.objects.create(name="Night Outreach")
rosa = User.objects.create_user("rosa", "a warm cup of tea", display_name="Rosa Lind")
Membership.objects.create(user=rosa, program=program, role=Role.OUTREACH_WORKER)
theo = User.objects.create_user("theo", "a warm cup of tea", display_name="Theo Park")
Membership.objects.create(user=theo, program=program, role=Role.OUTREACH_WORKER)
Shift.start(program, rosa, timezone.now()).workers.add(theo)
for name, west in [("Harbor", 10.0), ("Old Rail Yard", 10.2)]:
    ring = [[west, 50], [west + 0.1, 50], [west + 0.1, 50.1], [west, 50.1], [west, 50]]
    Area.objects.create(name=name, boundary={"type": "Polygon", "coordinates": [ring]})
for position, name in enumerate(["Socks", "Food", "Water", "Naloxone", "Conversation"]):
    ServiceType.objects.create(name=name, position=position)
Partner.objects.create(name="Lakeport Clinic")

call_command("runserver", "127.0.0.1:8765", "--noreload", "--insecure")
