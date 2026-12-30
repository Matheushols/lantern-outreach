"""The life of a profile, which begins and ends with the consent of the person."""

from collections.abc import Iterable

from django.db import transaction

from lantern.clients.models import Client, Consent, ConsentScope
from lantern.organization.models import AuditEntry, Program, User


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


def record_consent(client: Client, scopes: Iterable[str], method: str, author: User) -> None:
    Consent.objects.bulk_create(
        Consent(client=client, scope=scope, method=method, recorded_by=author) for scope in scopes
    )
