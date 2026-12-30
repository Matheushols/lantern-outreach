from datetime import timedelta

import pytest
from django.utils import timezone

from lantern.casework.life_cycle import NotPossible, close, lose_contact, open_case, resume
from lantern.casework.models import Case, CaseStatus
from lantern.clients.duplicates import merge
from lantern.clients.models import ConsentScope
from lantern.clients.profiles import withdraw
from lantern.organization.models import OutcomeType, Program, Role, User
from tests.conftest import Browser, PersonFactory, StaffFactory


def test_opens_a_case_and_assigns_it(
    signed_in: Browser, case_manager: User, person: PersonFactory, program: Program
) -> None:
    walter = person()
    browser = signed_in(case_manager)
    browser.post(f"/clients/{walter.pk}/cases/", {"program": program.pk})
    case = Case.objects.get()
    assert (case.status, case.manager) == (CaseStatus.OPEN, None)
    browser.post(f"/cases/{case.pk}/assign/", {"manager": case_manager.pk})
    case.refresh_from_db()
    assert (case.status, case.manager) == (CaseStatus.ACTIVE, case_manager)
    assert "Walter Finch" in browser.get("/cases/").text


def test_only_managers_of_the_program_can_be_assigned(
    signed_in: Browser, case_manager: User, case: Case, worker: User
) -> None:
    signed_in(case_manager).post(f"/cases/{case.pk}/assign/", {"manager": worker.pk})
    case.refresh_from_db()
    assert case.manager == case_manager


def test_one_current_case_per_program_even_after_a_merge(
    case: Case, person: PersonFactory, program: Program, manager: User
) -> None:
    other = person("Walt Finch")
    merge(case.client, other, manager)
    with pytest.raises(NotPossible):
        open_case(other, program, manager)
    assert Case.objects.visible_to(manager).get().person == other


def test_who_sees_a_case(
    signed_in: Browser,
    case: Case,
    worker: User,
    staff: StaffFactory,
    other_program: Program,
    manager: User,
) -> None:
    address = f"/cases/{case.pk}/"
    assert signed_in(manager).get(address).status_code == 200
    assert signed_in(worker).get(address).status_code == 403
    assert signed_in(staff(Role.CASE_MANAGER, other_program)).get(address).status_code == 404


def test_a_case_leaves_with_the_consent(case: Case, manager: User) -> None:
    withdraw(case.client, ConsentScope.PROFILE, manager)
    assert not Case.objects.visible_to(manager).exists()


@pytest.fixture
def housed(db: None) -> OutcomeType:
    return OutcomeType.objects.create(name="Housed")


def test_closes_with_an_outcome_and_reopens(
    signed_in: Browser, case_manager: User, case: Case, housed: OutcomeType
) -> None:
    browser = signed_in(case_manager)
    page = f"/cases/{case.pk}/state/"
    browser.post(page, {"step": "close"})
    case.refresh_from_db()
    assert case.status == CaseStatus.ACTIVE, "an outcome is required"
    browser.post(page, {"step": "close", "outcome": housed.pk})
    case.refresh_from_db()
    assert (case.status, case.outcome) == (CaseStatus.CLOSED, housed)
    browser.post(page, {"step": "resume"})
    case.refresh_from_db()
    assert (case.status, case.outcome, case.closed_at) == (CaseStatus.ACTIVE, None, None)


def test_a_case_without_contact_waits_90_days(
    case: Case, housed: OutcomeType, manager: User
) -> None:
    lose_contact(case, manager)
    with pytest.raises(NotPossible, match="90 days"):
        close(case, housed, manager)
    Case.objects.update(on_hold_since=timezone.now() - timedelta(days=91))
    close(case, housed, manager)
    case.refresh_from_db()
    assert case.status == CaseStatus.CLOSED


def test_impossible_steps_are_refused(case: Case, manager: User, housed: OutcomeType) -> None:
    with pytest.raises(NotPossible):
        resume(case, manager)
    close(case, housed, manager)
    with pytest.raises(NotPossible):
        lose_contact(case, manager)
    open_case(case.client, case.program, manager)
    with pytest.raises(NotPossible, match="another case"):
        resume(case, manager)
