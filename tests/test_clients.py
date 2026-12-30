from datetime import date

import pytest
from django.db import Error, connection, transaction

from lantern.clients.models import Client, Consent, ConsentScope
from lantern.clients.names import normalise
from lantern.clients.profiles import NotAllowed, create_profile
from lantern.organization.models import AuditEntry, Membership, Program, Role, User
from tests.conftest import Browser, PersonFactory


def new_profile(program: Program, **changes: object) -> dict[str, object]:
    data = {
        "display_name": "Walter Finch",
        "program": program.pk,
        "agreed": "on",
        "method": Consent.Method.SPOKEN,
    }
    return {name: value for name, value in {**data, **changes}.items() if value is not None}


def test_creates_a_profile_with_its_consent(
    signed_in: Browser, case_manager: User, program: Program
) -> None:
    signed_in(case_manager).post("/clients/new/", new_profile(program))
    consent = Client.objects.get().consents.get()
    assert (consent.scope, consent.method) == (ConsentScope.PROFILE, Consent.Method.SPOKEN)
    assert consent.recorded_by == case_manager


def test_c01_a_profile_without_consent_is_refused(
    signed_in: Browser, case_manager: User, program: Program
) -> None:
    page = signed_in(case_manager).post("/clients/new/", new_profile(program, agreed=None))
    assert "Without consent there is no profile" in page.text
    with pytest.raises(NotAllowed):
        create_profile(
            Client(display_name="X"), program=program, scopes=[], method="", author=case_manager
        )
    assert not Client.objects.exists()


def test_c01_the_database_refuses_it_too(person: PersonFactory) -> None:
    with pytest.raises(Error, match="needs a consent"), transaction.atomic():
        Client.objects.create(display_name="X")
        connection.check_constraints()
    walter = person()
    with pytest.raises(Error, match="needs a consent"), transaction.atomic():
        walter.consents.all().delete()
        connection.check_constraints()


def test_workers_do_not_create_profiles(signed_in: Browser, worker: User) -> None:
    assert signed_in(worker).get("/clients/new/").status_code == 403


def test_a_program_of_someone_else_is_refused(
    signed_in: Browser, case_manager: User, other_program: Program
) -> None:
    signed_in(case_manager).post("/clients/new/", new_profile(other_program))
    assert not Client.objects.exists()


@pytest.mark.parametrize(
    ("name", "expected"), [("José  Peña", "jose pena"), ("O'Neil-Smith", "o neil smith"), ("", "")]
)
def test_names_are_prepared_for_comparison(name: str, expected: str) -> None:
    assert normalise(name) == expected


def test_a02_a_client_of_another_program_looks_like_one_that_does_not_exist(
    signed_in: Browser, manager: User, person: PersonFactory, other_program: Program
) -> None:
    stranger = person(where=other_program)
    browser = signed_in(manager)
    hidden = browser.get(f"/clients/{stranger.pk}/")
    missing = browser.get("/clients/999999/")
    assert hidden.status_code == missing.status_code == 404
    assert hidden.content == missing.content
    assert "Walter" not in browser.get("/clients/").text
    assert not AuditEntry.objects.filter(action="opened").exists()


def test_a04_opening_a_profile_is_recorded(
    signed_in: Browser, case_manager: User, person: PersonFactory
) -> None:
    walter = person()
    signed_in(case_manager).get(f"/clients/{walter.pk}/")
    entry = AuditEntry.objects.get(action="opened")
    assert (entry.user_id, entry.object_type, entry.object_id) == (
        case_manager.pk,
        "client",
        str(walter.pk),
    )


def test_workers_see_only_the_name_and_basic_needs(
    signed_in: Browser, worker: User, person: PersonFactory
) -> None:
    walter = person(basic_needs="Size 11 boots", birth_date=date(1961, 5, 4))
    browser = signed_in(worker)
    text = browser.get(f"/clients/{walter.pk}/").text
    assert "Size 11 boots" in text
    assert "1961" not in text
    assert "Consent" not in text
    assert browser.get(f"/clients/{walter.pk}/change/").status_code == 403


def test_a_worker_who_manages_another_program_gains_nothing_here(
    signed_in: Browser, worker: User, person: PersonFactory, other_program: Program
) -> None:
    Membership.objects.create(user=worker, program=other_program, role=Role.PROGRAM_MANAGER)
    walter = person(birth_date=date(1961, 5, 4))
    browser = signed_in(User.objects.get(pk=worker.pk))
    assert "1961" not in browser.get(f"/clients/{walter.pk}/").text
    assert browser.get(f"/clients/{walter.pk}/change/").status_code == 404


def test_sharing_with_another_program_needs_its_own_consent(
    signed_in: Browser, case_manager: User, person: PersonFactory, other_program: Program
) -> None:
    private, open_to_all = person(), person(sharing=True)
    for client in (private, open_to_all):
        data = {"program": other_program.pk}
        signed_in(case_manager).post(f"/clients/{client.pk}/share/", data)
    assert other_program not in private.programs.all()
    assert other_program in open_to_all.programs.all()


def test_pages_about_people_are_not_kept_by_the_browser(
    signed_in: Browser, case_manager: User
) -> None:
    assert signed_in(case_manager).get("/clients/").headers["Cache-Control"] == "no-store"
