import pytest

from lantern.migration.checking import check, same_words
from lantern.migration.models import ImportBatch
from lantern.migration.reading import stage
from lantern.organization.models import Area, Program, ServiceType, User
from tests.conftest import Browser

COLUMNS = {
    "date": "Date",
    "area": "Zone",
    "services": "Given",
    "quantity": "How many",
    "name": "Who",
    "birth_date": "Born",
    "note": "Note",
}
HEADER = "Date,Zone,Given,How many,Who,Born,Note\n"


def checked(text: str, program: Program, author: User) -> ImportBatch:
    batch = stage((HEADER + text).encode(), "old.csv", program, author)
    batch.mapping = {"columns": COLUMNS, "date_format": "%m/%d/%Y"}
    batch.mapping["words"] = same_words(batch)
    batch.save()
    check(batch)
    return batch


def test_understands_a_row(
    program: Program, manager: User, area: Area, socks: ServiceType, food: ServiceType
) -> None:
    batch = checked(
        "01/02/2025,OLD RAIL YARD,socks; Food,,Walter Finch,05/04/1961,Tent\n", program, manager
    )
    row = batch.rows.get()
    assert row.problems == []
    assert row.content == {
        "date": "2025-01-02",
        "area": area.pk,
        "services": [[socks.pk, 1], [food.pk, 1]],
        "name": "Walter Finch",
        "birth_date": "1961-05-04",
        "note": "Tent",
    }


@pytest.mark.parametrize(
    ("row", "column"),
    [
        ("02/30/2025,Old Rail Yard,,,,,", "Date"),
        ("2025-01-02,Old Rail Yard,,,,,", "Date"),
        ("01/02/2099,Old Rail Yard,,,,,", "Date"),
        (",Old Rail Yard,,,,,", "Date"),
        ("01/02/2025,Atlantis,,,,,", "Zone"),
        ("01/02/2025,,,,,,", "Zone"),
        ("01/02/2025,Old Rail Yard,Fax,,,,", "Given"),
        ("01/02/2025,Old Rail Yard,Socks,many,,,", "How many"),
        ("01/02/2025,Old Rail Yard,Socks,0,,,", "How many"),
        ("01/02/2025,Old Rail Yard,Socks/Food,3,,,", "How many"),
        ("01/02/2025,Old Rail Yard,,,Walter,13/13/1961,", "Born"),
        ("01/02/2025,Old Rail Yard,,,,05/04/1961,", "Born"),
        ("01/02/2025,Old Rail Yard,,,???,,", "Who"),
    ],
)
def test_m03_a_problem_is_listed_with_row_and_column(
    row: str,
    column: str,
    program: Program,
    manager: User,
    area: Area,
    socks: ServiceType,
    food: ServiceType,
) -> None:
    batch = checked(f"01/02/2025,Old Rail Yard,,,,,\n{row}\n", program, manager)
    [bad] = batch.rows.exclude(problems=[])
    assert (bad.number, bad.content) == (3, None)
    assert [where for where, _ in bad.problems] == [column]


def test_a_manager_explains_the_old_words(
    signed_in: Browser, program: Program, manager: User, area: Area
) -> None:
    batch = stage((HEADER + "01/02/2025,The yard,,,,,\n").encode(), "old.csv", program, manager)
    browser = signed_in(manager)
    page = f"/imports/{batch.pk}/map/"
    browser.post(page, {**COLUMNS, "date_format": "%m/%d/%Y"})
    assert "has no area in the list" in browser.get(f"/imports/{batch.pk}/?problems").text
    browser.post(page, {"area_0": area.pk})
    assert batch.rows.get().content["area"] == area.pk


def test_a_column_has_one_meaning(
    signed_in: Browser, program: Program, manager: User, area: Area
) -> None:
    batch = stage((HEADER + "01/02/2025,The yard,,,,,\n").encode(), "old.csv", program, manager)
    data = {"date": "Date", "area": "Date", "date_format": "%m/%d/%Y"}
    page = signed_in(manager).post(f"/imports/{batch.pk}/map/", data, follow=True)
    assert "chosen twice" in page.text
