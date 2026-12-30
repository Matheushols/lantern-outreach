import pytest
from django.db import IntegrityError, transaction

from lantern.clients.links import link
from lantern.clients.models import EncounterLink, LinkOrigin
from lantern.clients.profiles import NotAllowed
from lantern.organization.models import Area, Program, Role, Shift, User
from tests.conftest import Browser, EncounterFactory, PersonFactory, StaffFactory


def test_finds_and_links_an_anonymous_encounter(
    signed_in: Browser,
    case_manager: User,
    person: PersonFactory,
    encounter: EncounterFactory,
    area: Area,
    shift: Shift,
) -> None:
    walter, blanket = person(), encounter()
    browser = signed_in(case_manager)
    page = f"/clients/{walter.pk}/encounters/"
    where = {"area": area.pk, "day": shift.service_date.isoformat()}
    assert list(browser.get(page, where).context["found"]) == [blanket]

    browser.post(f"{page}{blanket.pk}/")
    made = EncounterLink.objects.get()
    assert (made.client, made.origin, made.linked_by) == (
        walter,
        LinkOrigin.RECOGNISED,
        case_manager,
    )
    assert not browser.get(page, where).context["found"].exists()
    assert "Old Rail Yard" in browser.get(f"/clients/{walter.pk}/").text


def test_nothing_is_suggested_without_place_and_day(
    signed_in: Browser, case_manager: User, person: PersonFactory, encounter: EncounterFactory
) -> None:
    encounter()
    page = signed_in(case_manager).get(f"/clients/{person().pk}/encounters/")
    assert page.context["found"] is None


def test_c03_two_active_links_are_refused(
    person: PersonFactory, encounter: EncounterFactory, case_manager: User
) -> None:
    blanket = encounter()
    link(blanket, person("A"), LinkOrigin.RECOGNISED, case_manager)
    other = person("B")
    with pytest.raises(NotAllowed):
        link(blanket, other, LinkOrigin.RECOGNISED, case_manager)
    with pytest.raises(IntegrityError), transaction.atomic():
        EncounterLink.objects.create(
            encounter=blanket, client=other, origin=LinkOrigin.RECORDED, linked_by=case_manager
        )


def test_an_encounter_of_another_program_cannot_be_linked(
    signed_in: Browser,
    person: PersonFactory,
    encounter: EncounterFactory,
    staff: StaffFactory,
    other_program: Program,
) -> None:
    stranger = person(where=other_program)
    outsider = signed_in(staff(Role.CASE_MANAGER, other_program))
    address = f"/clients/{stranger.pk}/encounters/{encounter().pk}/"
    assert outsider.post(address).status_code == 404


def test_c02_undoing_keeps_the_history_and_frees_the_encounter(
    signed_in: Browser, person: PersonFactory, encounter: EncounterFactory, case_manager: User
) -> None:
    blanket, walter = encounter(), person()
    made = link(blanket, walter, LinkOrigin.RECOGNISED, case_manager)
    browser = signed_in(case_manager)
    browser.post(f"/clients/{walter.pk}/links/{made.pk}/undo/")
    made.refresh_from_db()
    undone_at = made.undone_at
    assert made.undone_by == case_manager
    assert "Undone by" in browser.get(f"/clients/{walter.pk}/").text

    browser.post(f"/clients/{walter.pk}/links/{made.pk}/undo/")
    made.refresh_from_db()
    assert made.undone_at == undone_at, "undoing twice changes nothing"
    link(blanket, person("Someone Else"), LinkOrigin.RECOGNISED, case_manager)
    assert EncounterLink.objects.filter(encounter=blanket).count() == 2


def test_confirms_a_person_named_on_the_phone(
    signed_in: Browser, person: PersonFactory, encounter: EncounterFactory, case_manager: User
) -> None:
    walter, named = person("Walter Finch"), encounter(clientHint="Walt Finch")
    browser = signed_in(case_manager)
    rows = browser.get("/clients/named/").context["rows"]
    assert [(row[0], list(row[1])) for row in rows] == [(named, [walter])]

    browser.post("/clients/named/", {"encounter": named.pk, "client": walter.pk})
    named.refresh_from_db()
    assert named.client_hint == ""
    assert EncounterLink.objects.get().origin == LinkOrigin.RECORDED


def test_a_name_can_be_discarded(
    signed_in: Browser, encounter: EncounterFactory, case_manager: User
) -> None:
    named = encounter(clientHint="Nobody")
    signed_in(case_manager).post("/clients/named/", {"encounter": named.pk, "client": ""})
    named.refresh_from_db()
    assert named.client_hint == ""
    assert not EncounterLink.objects.exists()


def test_a_named_encounter_is_not_offered_as_anonymous(
    signed_in: Browser,
    person: PersonFactory,
    encounter: EncounterFactory,
    case_manager: User,
    area: Area,
    shift: Shift,
) -> None:
    encounter(clientHint="Walt")
    where = {"area": area.pk, "day": shift.service_date.isoformat()}
    page = signed_in(case_manager).get(f"/clients/{person().pk}/encounters/", where)
    assert not page.context["found"].exists()
