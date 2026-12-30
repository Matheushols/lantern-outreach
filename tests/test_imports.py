import pytest

from lantern.migration.planning import planned, preview
from lantern.organization.models import Area, Program, ServiceType, User
from lantern.outreach.models import Encounter
from tests.conftest import Browser
from tests.test_checking import checked

ROWS = """\
01/02/2025,Old Rail Yard,Socks,2,Walter Finch,05/04/1961,
01/02/2025,Old Rail Yard,Socks,2,Walter Finch,05/04/1961,
01/03/2025,Old Rail Yard,Food,,walter finch,05/04/1961,
02/03/2025,Old Rail Yard,,,,,Anonymous
02/30/2025,Old Rail Yard,,,,,Impossible
"""


@pytest.fixture(autouse=True)
def lists(area: Area, socks: ServiceType, food: ServiceType) -> None:
    pass


def test_the_preview_counts_and_saves_nothing(
    signed_in: Browser, program: Program, manager: User
) -> None:
    batch = checked(ROWS, program, manager)
    shown = preview(batch)
    assert (shown.read, shown.problems, shown.encounters, shown.people) == (5, 1, 4, 1)
    assert shown.months == [("2025-01", 3, 5), ("2025-02", 1, 0)]
    assert "Nothing was saved yet" in signed_in(manager).get(f"/imports/{batch.pk}/").text
    assert not Encounter.objects.exists()


def test_identifiers_depend_on_the_content(program: Program, manager: User) -> None:
    first = {item.id for item in planned(checked(ROWS, program, manager))}
    turned = "".join(reversed(ROWS.splitlines(keepends=True)))
    assert {item.id for item in planned(checked(turned, program, manager))} == first
    assert len(first) == 4, "two equal rows are two encounters"
