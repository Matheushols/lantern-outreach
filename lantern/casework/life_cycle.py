"""The states of a case (section 9.4)."""

from django.db import models, transaction

from lantern.casework.models import Case, CaseStatus
from lantern.clients.models import Client
from lantern.organization.models import AuditEntry, Membership, Program, Role, User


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


def _lock(case: Case) -> Case:
    return Case.objects.select_for_update().get(pk=case.pk)
