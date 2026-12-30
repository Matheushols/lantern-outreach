import pytest

from lantern.organization.models import ServiceType, User
from lantern.reporting.models import SavedReport
from tests.conftest import Browser, EncounterFactory

BY_AREA = {"kind": "encounters", "group_1": "area", "period": "this_year"}


def test_builds_a_report(
    signed_in: Browser, manager: User, encounter: EncounterFactory, socks: ServiceType
) -> None:
    encounter(services=[{"type": socks.pk, "quantity": 3}])
    encounter()
    data = {**BY_AREA, "kind": "services", "group_2": "staff", "service": socks.pk}
    table = signed_in(manager).get("/reports/", data).context["table"]
    assert table.headers == ["Area", "Staff member"]
    assert table.rows == [(("Old Rail Yard", "Rosa Lind"), 3)]


@pytest.mark.parametrize(
    "wrong",
    [
        {"kind": "everything"},
        {"group_2": "area"},
        {"kind": "outcomes"},
        {"group_1": "note"},
        {"period": "custom", "first": "2027-02-01", "last": "2027-01-01"},
    ],
)
def test_impossible_reports(signed_in: Browser, manager: User, wrong: dict[str, str]) -> None:
    page = signed_in(manager).get("/reports/", {**BY_AREA, **wrong})
    assert page.status_code == 200
    assert "table" not in page.context


def test_a_shared_report_shows_each_reader_their_own_figures(
    signed_in: Browser,
    manager: User,
    executive: User,
    case_manager: User,
    encounter: EncounterFactory,
) -> None:
    encounter()
    browser = signed_in(manager)
    data = {"name": "Areas", "shared_with": "executive"}
    browser.post("/reports/save/?kind=encounters&group_1=area&period=this_year", data)
    report = SavedReport.objects.get()
    assert report.definition == BY_AREA
    page = f"/reports/saved/{report.pk}/"
    assert browser.get(page, follow=True).context["table"].total == 1
    assert signed_in(executive).get(page, follow=True).context["table"].total is None
    assert signed_in(case_manager).get(page).status_code == 404
    signed_in(executive).post(page)
    assert SavedReport.objects.exists(), "only the owner deletes it"
    browser.post(page)
    assert not SavedReport.objects.exists()


def test_the_executive_does_not_compare_people(signed_in: Browser, executive: User) -> None:
    page = signed_in(executive).get("/reports/", {**BY_AREA, "group_1": "staff"})
    assert "table" not in page.context
