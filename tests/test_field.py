from django.test import Client
from django.utils import timezone

from lantern.organization.models import Area, Role, ServiceType, Shift, User
from tests.conftest import Browser, StaffFactory


def test_the_shell_opens_for_anyone_and_names_no_one(
    client: Client, signed_in: Browser, worker: User
) -> None:
    anonymous = client.get("/field/")
    assert anonymous.status_code == 200
    assert signed_in(worker).get("/field/").text == anonymous.text


def test_field_data_requires_signing_in(client: Client, db: None) -> None:
    assert client.get("/api/field").status_code == 401


def test_field_data_has_the_lists_in_use(
    signed_in: Browser,
    worker: User,
    staff: StaffFactory,
    shift: Shift,
    area: Area,
    socks: ServiceType,
) -> None:
    ServiceType.objects.create(name="Fax", is_active=False)
    theo = staff(Role.OUTREACH_WORKER)
    Shift.start(shift.program, theo, timezone.now())
    data = signed_in(worker).get("/api/field").json()
    assert [service["name"] for service in data["services"]] == ["Socks"]
    assert [entry["id"] for entry in data["shifts"]] == [shift.pk], "only shifts of the worker"
