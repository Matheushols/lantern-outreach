import pytest
from django.db import Error, connection, transaction

from lantern.clients.models import Client, Consent, ConsentScope
from lantern.clients.names import normalise
from lantern.clients.profiles import NotAllowed, create_profile
from lantern.organization.models import Program, User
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
