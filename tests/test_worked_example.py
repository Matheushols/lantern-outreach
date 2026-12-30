"""E01: the story of section 15 of the specification, from the phone to the report."""

import io
import re
from datetime import timedelta

import pytest
from django.core.management import CommandError, call_command
from django.test import Client as BrowserClient
from django.utils import timezone

from lantern.clients.links import link
from lantern.clients.models import Client, ConsentScope, DuplicatePair, LinkOrigin
from lantern.clients.profiles import create_profile
from lantern.demo.city import BLANKET_NOTE, City, build, settle
from lantern.organization.models import User
from lantern.outreach.models import Encounter
from lantern.reporting.models import ContractTarget
from lantern.reporting.progress import progress
from tests.conftest import Browser, seal


def figures(city: City) -> list[tuple[int | None, float | None]]:
    targets = ContractTarget.objects.filter(program=city.program).order_by("-target")
    return [(p.reached, p.percent) for p in (progress(t, protected=False) for t in targets)]


@pytest.mark.django_db
def test_e01_the_worked_example(phone: Browser, signed_in: Browser) -> None:
    night = timezone.localdate() - timedelta(days=1)
    city = build(night, lambda username: username)
    assert [reached for reached, _ in figures(city)] == [374, 175]

    # The answer to the first attempt is lost, so the phone sends everything again.
    browser = phone(city.users["rosa"])
    for _ in range(2):
        records = [seal(record) for record in city.records]
        body = {"sentAt": timezone.now().isoformat(), "records": records}
        answer = browser.post("/api/sync", body, content_type="application/json").json()
        assert {result["status"] for result in answer["results"]} == {"saved"}
    assert Encounter.objects.filter(shift=city.night).count() == 38
    settle(city)
    assert len(city.people) == 14
    assert len(set(city.people.values())) == 12
    assert figures(city) == [(412, 68.7), (180, 75.0)]

    # The man with the dog comes to the office, and agrees to a profile.
    walter = create_profile(
        Client(display_name="Walter Finch"),
        program=city.program,
        scopes=[ConsentScope.PROFILE],
        method="spoken",
        author=city.users["ines"],
    )
    blanket = Encounter.objects.get(note=BLANKET_NOTE)
    link(blanket, walter, LinkOrigin.RECOGNISED, city.users["ines"])
    assert [reached for reached, _ in figures(city)] == [412, 181]

    day = {"period": "custom", "first": night.isoformat(), "last": night.isoformat()}
    page = signed_in(city.users["helen"]).get("/dashboard/", day)
    shown = {labels[0]: value for labels, value in page.context["tables"][0].rows}
    assert shown == {"Harbor": 16, "Mill District": 11, "Old Rail Yard": None, "Eastgate": None}
    assert page.context["tables"][0].total == 38


@pytest.mark.django_db
def test_the_demonstration_can_be_used_at_once() -> None:
    output = io.StringIO()
    call_command("load_demo", stdout=output)
    assert DuplicatePair.objects.count() == 1
    printed = re.search(r"paul\s+(\S+).*code (\w+)", output.getvalue(), re.DOTALL)
    assert printed
    password, key = printed.groups()
    code = io.StringIO()
    call_command("code", key, stdout=code)
    browser = BrowserClient()
    browser.post("/sign-in/", {"username": "paul", "password": password})
    browser.post("/sign-in/code/", {"code": code.getvalue().strip()})
    assert browser.get("/dashboard/").status_code == 200


def test_the_demonstration_never_touches_existing_data(user: User) -> None:
    with pytest.raises(CommandError, match="data here already"):
        call_command("load_demo")
    assert User.objects.get() == user
