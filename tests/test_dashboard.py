from datetime import date, timedelta

import pytest
from django.utils import timezone

from lantern.organization.models import Area, Program, Role, User
from lantern.reporting.periods import Period, days_of
from tests.conftest import Browser, EncounterFactory, StaffFactory


@pytest.mark.parametrize(
    ("period", "today", "first", "last"),
    [
        (Period.THIS_MONTH, date(2028, 2, 10), date(2028, 2, 1), date(2028, 2, 29)),
        (Period.LAST_MONTH, date(2027, 1, 31), date(2026, 12, 1), date(2026, 12, 31)),
        (Period.THIS_QUARTER, date(2027, 12, 31), date(2027, 10, 1), date(2027, 12, 31)),
        (Period.LAST_QUARTER, date(2027, 2, 1), date(2026, 10, 1), date(2026, 12, 31)),
        (Period.THIS_YEAR, date(2027, 6, 1), date(2027, 1, 1), date(2027, 12, 31)),
    ],
)
def test_periods(period: Period, today: date, first: date, last: date) -> None:
    assert days_of(period, today) == (first, last)


def test_filters(signed_in: Browser, manager: User, encounter: EncounterFactory) -> None:
    harbor = Area.objects.create(name="Harbor")
    encounter(), encounter(area=harbor.pk)
    browser = signed_in(manager)
    first_page = browser.get("/dashboard/")
    assert first_page.context["headlines"][0].total == 2
    assert '<option value="this_quarter" selected>' in first_page.text
    only_harbor = browser.get("/dashboard/", {"area": harbor.pk}, headers={"HX-Request": "1"})
    assert only_harbor.context["headlines"][0].total == 1
    assert "<html" not in only_harbor.text
    past = timezone.localdate() - timedelta(days=400)
    custom = {"period": "custom", "first": past.isoformat(), "last": past.isoformat()}
    assert browser.get("/dashboard/", custom).context["headlines"][0].total == 0
    assert "Choose both dates" in browser.get("/dashboard/", {"period": "custom"}).text


def test_the_program_of_someone_else_cannot_be_chosen(
    signed_in: Browser, staff: StaffFactory, other_program: Program, encounter: EncounterFactory
) -> None:
    program = encounter().shift.program
    browser = signed_in(staff(Role.PROGRAM_MANAGER, other_program))
    assert "headlines" not in browser.get("/dashboard/", {"program": program.pk}).context
    assert browser.get("/dashboard/").context["headlines"][0].total == 0
