"""The states of a case (section 9.4)."""

from django.db import models, transaction
from django.utils import timezone

from lantern.casework.models import Case, CaseStatus
from lantern.clients.models import Client
from lantern.organization.models import AuditEntry, Membership, OutcomeType, Program, Role, User


class NotPossible(Exception):
    """The case cannot take this step now. The message can be shown."""


def possible_managers(program: Program) -> models.QuerySet[User]:
    memberships = Membership.objects.filter(
        program=program, role__in=[Role.CASE_MANAGER, Role.PROGRAM_MANAGER]
    )
    return User.objects.filter(is_active=True, pk__in=memberships.values("user"))


@transaction.atomic
def open_case(client: Client, program: Program, author: User) -> Case:
    Client.objects.select_for_update().get(pk=client.pk)
    current = Case.objects.filter(client__in=client.family(), program=program)
    if current.exclude(status=CaseStatus.CLOSED).exists():
        raise NotPossible("This person already has a case in this program.")
    case = Case.objects.create(client=client, program=program)
    AuditEntry.record(author, "opened a new", case)
    return case


@transaction.atomic
def assign(case: Case, manager: User, author: User) -> None:
    case = _lock(case)
    if case.status == CaseStatus.CLOSED:
        raise NotPossible("Reopen the case first.")
    if case.status == CaseStatus.OPEN:
        case.status = CaseStatus.ACTIVE
    case.manager = manager
    case.save(update_fields=["status", "manager"])
    AuditEntry.record(author, f"assigned user {manager.pk} to", case)


@transaction.atomic
def lose_contact(case: Case, author: User) -> None:
    case = _lock(case)
    _require(case, CaseStatus.ACTIVE)
    case.status, case.on_hold_since = CaseStatus.ON_HOLD, timezone.now()
    case.save()
    AuditEntry.record(author, "put on hold", case)


@transaction.atomic
def resume(case: Case, author: User) -> None:
    """Contact again, or a closed case that is reopened. The old outcome stays in the log."""
    case = _lock(case)
    _require(case, CaseStatus.ON_HOLD, CaseStatus.CLOSED)
    others = Case.objects.filter(client__in=case.person.family(), program=case.program)
    if others.exclude(pk=case.pk).exclude(status=CaseStatus.CLOSED).exists():
        raise NotPossible("This person already has another case in this program.")
    if case.outcome_id:
        AuditEntry.record(author, f"reopened, with outcome {case.outcome_id},", case)
    else:
        AuditEntry.record(author, "resumed", case)
    case.status = CaseStatus.ACTIVE
    case.on_hold_since = case.closed_at = case.outcome = None
    case.save()


@transaction.atomic
def close(case: Case, outcome: OutcomeType, author: User) -> None:
    case = _lock(case)
    _require(case, CaseStatus.ACTIVE, CaseStatus.ON_HOLD)
    if case.status == CaseStatus.ON_HOLD and not case.ready_for_review:
        raise NotPossible("Contact was lost less than 90 days ago. The person may still return.")
    case.status, case.on_hold_since = CaseStatus.CLOSED, None
    case.closed_at, case.outcome = timezone.now(), outcome
    case.save()
    AuditEntry.record(author, f"closed with outcome {outcome.pk}", case)


def _require(case: Case, *states: CaseStatus) -> None:
    if case.status not in states:
        raise NotPossible("The state of the case has changed. Look at it again.")


def _lock(case: Case) -> Case:
    return Case.objects.select_for_update().get(pk=case.pk)
