from datetime import timedelta

import pytest
from django.utils import timezone

from lantern.organization.models import Area, Program, User
from lantern.reporting.choices import MeasureKind
from lantern.reporting.models import ContractTarget, Measure
from lantern.reporting.progress import progress
from tests.conftest import Browser, EncounterFactory


@pytest.fixture
def target(program: Program) -> ContractTarget:
    today = timezone.localdate()
    return ContractTarget.objects.create(
        name="City contract",
        program=program,
        measure=Measure.objects.create(name="Encounters", kind=MeasureKind.ENCOUNTERS),
        target=600,
        starts_on=today - timedelta(days=30),
        ends_on=today + timedelta(days=30),
    )


def test_progress_of_a_target(target: ContractTarget, encounter: EncounterFactory) -> None:
    for _ in range(3):
        encounter()
    assert (
        progress(target, protected=False).reached,
        progress(target, protected=True).reached,
    ) == (
        3,
        None,
    )
    assert progress(target, protected=False).percent == 0.5


def test_a_manager_sets_targets_only_for_their_programs(
    signed_in: Browser, manager: User, target: ContractTarget, other_program: Program
) -> None:
    browser = signed_in(manager)
    data = {
        "name": "Another",
        "program": other_program.pk,
        "measure": target.measure.pk,
        "target": 10,
        "starts_on": "2027-01-01",
        "ends_on": "2027-03-31",
    }
    browser.post("/targets/new/", data)
    assert ContractTarget.objects.count() == 1
    browser.post("/targets/new/", {**data, "program": target.program.pk, "ends_on": "2026-01-01"})
    assert ContractTarget.objects.count() == 1
    browser.post("/targets/new/", {**data, "program": target.program.pk})
    assert ContractTarget.objects.count() == 2
    assert "City contract" in browser.get("/targets/").text


def test_a_measure_of_cases_has_no_area(signed_in: Browser, manager: User) -> None:
    area = Area.objects.create(name="Harbor")
    data = {"name": "Housed in Harbor", "kind": "outcomes", "area": area.pk}
    assert "have no area" in signed_in(manager).post("/measures/new/", data).text
