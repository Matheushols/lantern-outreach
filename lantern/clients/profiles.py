"""The life of a profile, which begins and ends with the consent of the person."""

from collections.abc import Iterable

from django.db import transaction
from django.utils import timezone

from lantern.clients.models import Client, ClientStatus, Consent, ConsentScope
from lantern.organization.models import AuditEntry, Program, Role, User


class NotAllowed(Exception):
    """A rule about consent forbids it. The message can be shown."""


@transaction.atomic
def create_profile(
    client: Client,
    *,
    program: Program,
    scopes: Iterable[str],
    method: str,
    author: User,
) -> Client:
    """Creates the profile and the consent together, or neither (R07)."""
    if ConsentScope.PROFILE not in scopes:
        raise NotAllowed("A profile needs the consent of the person.")
    client.save()
    client.programs.add(program)
    record_consent(client, scopes, method, author)
    AuditEntry.record(author, "created", client)
    return client


@transaction.atomic
def share(client: Client, program: Program, author: User) -> None:
    if not client.agreed_to(ConsentScope.SHARING):
        raise NotAllowed("The person did not agree to show the profile to other programs.")
    client.programs.add(program)
    AuditEntry.record(author, f"shared with program {program.pk}", client)


@transaction.atomic
def withdraw(client: Client, scope: ConsentScope, author: User) -> None:
    """Respects a change of mind at once (R09).

    Without the main consent the profile leaves daily use. Without the consent to share, it stays
    only in the programs of whoever records the withdrawal.
    """
    client = Client.objects.select_for_update().get(pk=client.pk)
    family = client.family()  # the person withdraws, however many profiles they had
    ending = Consent.objects.filter(client__in=family, withdrawn_at=None)
    if scope == ConsentScope.SHARING:
        ending = ending.filter(scope=ConsentScope.SHARING)
        own = author.programs(Role.CASE_MANAGER, Role.PROGRAM_MANAGER)
        for profile in family:
            profile.programs.set(profile.programs.filter(pk__in=own))
    else:
        client.status = ClientStatus.WITHDRAWN
        client.save(update_fields=["status"])
    ending.update(withdrawn_at=timezone.now())
    AuditEntry.record(author, f"withdrew the {scope} consent of", client)


@transaction.atomic
def consent_again(client: Client, scopes: Iterable[str], method: str, author: User) -> None:
    client = Client.objects.select_for_update().get(pk=client.pk)
    if ConsentScope.PROFILE not in scopes:
        raise NotAllowed("A profile needs the consent of the person.")
    record_consent(client, scopes, method, author)
    client.status = ClientStatus.ACTIVE
    client.save(update_fields=["status"])
    AuditEntry.record(author, "recorded a new consent of", client)


@transaction.atomic
def erase(client: Client, author: User) -> None:
    """Removes the profile and all that hangs from it. Its encounters become anonymous for good."""
    if client.status == ClientStatus.ACTIVE:
        raise NotAllowed("Only a profile without consent can be erased.")
    AuditEntry.record(author, "erased", client)
    client.delete()


def record_consent(client: Client, scopes: Iterable[str], method: str, author: User) -> None:
    Consent.objects.bulk_create(
        Consent(client=client, scope=scope, method=method, recorded_by=author) for scope in scopes
    )
