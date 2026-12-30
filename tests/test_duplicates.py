from datetime import date

import pytest

from lantern.clients.duplicates import find_duplicates, merge
from lantern.clients.links import link
from lantern.clients.models import Client, Consent, ConsentScope, DuplicatePair, LinkOrigin
from lantern.clients.profiles import NotAllowed, withdraw
from lantern.organization.models import Program, User
from tests.conftest import Browser, EncounterFactory, PersonFactory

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


def test_a_merge_moves_nothing_and_shows_everything(
    signed_in: Browser,
    manager: User,
    person: PersonFactory,
    encounter: EncounterFactory,
) -> None:
    john, jon = person("John Smith"), person("Johnny Smith")
    made = link(encounter(), jon, LinkOrigin.RECOGNISED, manager)
    find_duplicates()
    browser = signed_in(manager)
    browser.post(f"/clients/duplicates/{DuplicatePair.objects.get().pk}/", {"keep": "first"})

    made.refresh_from_db()
    assert made.client == jon, "the data stays where it was"
    assert "Old Rail Yard" in browser.get(f"/clients/{john.pk}/").text
    assert browser.get(f"/clients/{jon.pk}/").status_code == 404
    assert list(Client.objects.visible_to(manager).named("johnny")) == [john]


def test_c06_merging_into_a_merged_profile_points_to_the_final_one(
    person: PersonFactory, manager: User
) -> None:
    a, b, c, d = (person(name) for name in "ABCD")
    merge(b, a, manager)
    merge(c, b, manager)
    merge(a, d, manager)
    assert set(Client.objects.filter(merged_into=d)) == {a, b, c}
    with pytest.raises(NotAllowed):
        merge(d, b, manager)


def test_profiles_of_different_programs_need_the_consent_to_share(
    person: PersonFactory, manager: User, other_program: Program
) -> None:
    here, there = person("John"), person("Jon", where=other_program)
    with pytest.raises(NotAllowed, match="different programs"):
        merge(there, here, manager)
    merge(there, person("Johnny", sharing=True), manager)


def test_a_withdrawal_covers_the_merged_profiles(person: PersonFactory, manager: User) -> None:
    john, jon = person("John"), person("Jon")
    merge(jon, john, manager)
    withdraw(john, ConsentScope.PROFILE, manager)
    assert not Consent.objects.filter(withdrawn_at=None).exists()
