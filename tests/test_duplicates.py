from datetime import date

import pytest

from lantern.clients.duplicates import find_duplicates
from lantern.clients.models import DuplicatePair
from lantern.organization.models import Program, User
from tests.conftest import Browser, PersonFactory

MAY = date(1961, 5, 4)


@pytest.mark.parametrize(
    ("first", "second", "suggested"),
    [
        (("John Smith", None), ("Jon Smith", None), True),
        (("John Smith", None), ("Smith, John", MAY), True),
        (("John Smith", MAY), ("John Smyth", MAY), True),
        (("John Smith", MAY), ("John Smith", date(1961, 4, 5)), True),
        (("John Smith", MAY), ("John Smith", date(1987, 1, 9)), False),
        (("John Smith", MAY), ("Marta Reyes", MAY), False),
    ],
)
def test_what_is_suggested(
    person: PersonFactory,
    first: tuple[str, date | None],
    second: tuple[str, date | None],
    suggested: bool,
) -> None:
    for name, birth_date in (first, second):
        person(name, birth_date=birth_date)
    assert find_duplicates() == int(suggested)


def test_a_decided_pair_does_not_return(
    signed_in: Browser, manager: User, person: PersonFactory
) -> None:
    person("John Smith"), person("Jon Smith")
    browser = signed_in(manager)
    browser.post("/clients/duplicates/look/")
    pair = DuplicatePair.objects.get()
    browser.post(f"/clients/duplicates/{pair.pk}/", {"decision": "different"})
    assert find_duplicates() == 0
    assert not browser.get("/clients/duplicates/").context["pairs"]


def test_a_pair_with_someone_out_of_reach_is_not_shown(
    signed_in: Browser, manager: User, person: PersonFactory, other_program: Program
) -> None:
    person("John Smith"), person("Jon Smith", where=other_program)
    find_duplicates()
    browser = signed_in(manager)
    assert not browser.get("/clients/duplicates/").context["pairs"]
    pair = DuplicatePair.objects.get()
    assert browser.get(f"/clients/duplicates/{pair.pk}/").status_code == 404
