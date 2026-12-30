from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from lantern.organization.models import Area, Program, Role, ServiceType, Shift, User
from lantern.outreach.content import EncounterData, InvalidContent
from lantern.outreach.models import Encounter
from tests.conftest import ContentFactory, EncounterFactory, StaffFactory


def test_an_anonymous_encounter_needs_only_shift_and_area(
    encounter: EncounterFactory, area: Area, shift: Shift
) -> None:
    saved = encounter()
    assert (saved.shift, saved.area, saved.client_hint) == (shift, area, "")


def test_stores_the_services_given(
    encounter: EncounterFactory, socks: ServiceType, food: ServiceType
) -> None:
    saved = encounter(
        services=[{"type": food.pk, "quantity": 1}, {"type": socks.pk, "quantity": 2}]
    )
    assert [str(line) for line in saved.services.all()] == ["Socks × 2", "Food"]


@pytest.mark.parametrize(
    "changes",
    [
        {"id": "not-an-identifier"},
        {"shift": None},
        {"area": True},
        {"recordedAt": "2027-01-19T22:00:00"},
        {"recordedAt": "yesterday"},
        {"services": [{"type": 1, "quantity": 0}]},
        {"services": [{"type": 1, "quantity": 1}, {"type": 1, "quantity": 2}]},
        {"services": "socks"},
        {"note": "x" * 501},
        {"note": "\x00"},
        {"clientHint": 7},
    ],
)
def test_refuses_malformed_content(content: ContentFactory, changes: dict[str, object]) -> None:
    with pytest.raises(InvalidContent):
        EncounterData.read(content(**changes))


@pytest.mark.parametrize("field", ["shift", "area", "referral", "service"])
def test_refuses_unknown_references(content: ContentFactory, field: str) -> None:
    unknown = 999_999
    change = (
        {"services": [{"type": unknown, "quantity": 1}]} if field == "service" else {field: unknown}
    )
    with pytest.raises(InvalidContent):
        EncounterData.read(content(**change)).check_references()


def test_the_author_must_belong_to_the_shift(content: ContentFactory, staff: StaffFactory) -> None:
    stranger = staff(Role.OUTREACH_WORKER)
    with pytest.raises(InvalidContent, match="did not take part"):
        EncounterData.read(content(recordedBy=stranger.pk)).check_references()


def test_who_sees_an_encounter(
    encounter: EncounterFactory,
    worker: User,
    manager: User,
    executive: User,
    administrator: User,
    staff: StaffFactory,
    other_program: Program,
) -> None:
    encounter()
    colleague = staff(Role.OUTREACH_WORKER)
    stranger = staff(Role.PROGRAM_MANAGER, other_program)
    people = [worker, manager, colleague, stranger, executive, administrator]
    seen = [Encounter.objects.visible_to(person).count() for person in people]
    assert seen == [1, 1, 0, 0, 0, 0]


def test_f09_after_midnight_counts_on_the_first_day(
    program: Program, worker: User, encounter: EncounterFactory
) -> None:
    here = ZoneInfo("America/Chicago")
    shift = Shift.start(program, worker, datetime(2027, 1, 19, 22, 0, tzinfo=here))
    late = datetime(2027, 1, 20, 1, 30, tzinfo=here)
    saved = encounter(shift=shift.pk, recordedAt=late.isoformat())

    first, second = date(2027, 1, 19), date(2027, 1, 20)
    assert list(Encounter.objects.between(first, first)) == [saved]
    assert not Encounter.objects.between(second, second).exists()
    assert saved.recorded_at == late
