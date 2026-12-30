"""Starts Lantern for the tests of the field app."""

from new_database import prepare, serve

prepare("lantern_browser")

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

serve(8765)
