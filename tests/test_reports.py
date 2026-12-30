import csv
import io

import pytest
from openpyxl import load_workbook

from lantern.organization.models import Area, AuditEntry, ServiceType, User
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


def read_csv(content: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(content.decode("utf-8-sig"))))


def test_p01_dashboard_report_and_exports_agree(
    signed_in: Browser, manager: User, encounter: EncounterFactory
) -> None:
    for _ in range(3):
        encounter()
    browser = signed_in(manager)
    dashboard = browser.get("/dashboard/", {"period": "this_year"}).context["tables"][0]
    report = browser.get("/reports/", BY_AREA).context["table"]
    assert dashboard.rows == report.rows == [(("Old Rail Yard",), 3)]
    internal = {**BY_AREA, "internal": ""}
    in_csv = read_csv(browser.get("/reports/export/", internal).content)
    assert in_csv[-2:] == [["Old Rail Yard", "3"], ["Total", "3"]]
    file = browser.get("/reports/export/", {**internal, "format": "xlsx"}).content
    sheet = load_workbook(io.BytesIO(file)).active
    assert [[cell.value for cell in row] for row in sheet.iter_rows()][-2:] == [
        ["Old Rail Yard", 3],
        ["Total", 3],
    ]


def test_an_export_is_protected_unless_asked_otherwise(
    signed_in: Browser, manager: User, executive: User, encounter: EncounterFactory
) -> None:
    encounter()
    for person, extra in [(manager, {}), (executive, {"internal": ""})]:
        rows = read_csv(signed_in(person).get("/reports/export/", {**BY_AREA, **extra}).content)
        assert rows[-1] == ["Total", "not shown"]
        assert f"Exported by {person}" in rows[1][0]
    assert AuditEntry.objects.filter(action__startswith="exported").count() == 2


def test_p04_a_cell_that_looks_like_a_formula_is_text(
    signed_in: Browser, manager: User, encounter: EncounterFactory
) -> None:
    Area.objects.create(name="=1+1")
    encounter(area=Area.objects.get(name="=1+1").pk)
    browser = signed_in(manager)
    data = {**BY_AREA, "internal": ""}
    assert read_csv(browser.get("/reports/export/", data).content)[-2][0] == "'=1+1"
    file = browser.get("/reports/export/", {**data, "format": "xlsx"}).content
    cells = [cell for row in load_workbook(io.BytesIO(file)).active.iter_rows() for cell in row]
    [cell] = [cell for cell in cells if cell.value == "=1+1"]
    assert cell.data_type == "s"
