"""Connecting an encounter to a person who agreed to it (R08)."""

from django.db import IntegrityError, transaction
from django.utils import timezone

from lantern.clients.models import Client, ConsentScope, EncounterLink, LinkOrigin
from lantern.clients.profiles import NotAllowed
from lantern.organization.models import AuditEntry, User
from lantern.outreach.models import Encounter


@transaction.atomic
def link(encounter: Encounter, client: Client, origin: LinkOrigin, author: User) -> EncounterLink:
    # The lock prevents a link and a withdrawal of consent from passing each other.
    client = Client.objects.select_for_update().get(pk=client.pk)
    if not client.agreed_to(ConsentScope.PROFILE):
        raise NotAllowed("There is no consent in force.")
    try:
        with transaction.atomic():
            made = EncounterLink.objects.create(
                encounter=encounter, client=client, origin=origin, linked_by=author
            )
    except IntegrityError as error:
        raise NotAllowed("This encounter is already linked to someone.") from error
    AuditEntry.record(author, "linked", made)
    return made


def undo_link(made: EncounterLink, author: User) -> None:
    """Ends the link and keeps it as history. The encounter becomes anonymous again."""
    active = EncounterLink.objects.filter(pk=made.pk, undone_at=None)
    if active.update(undone_at=timezone.now(), undone_by=author):
        AuditEntry.record(author, "undid", made)


@transaction.atomic
def settle_hint(encounter: Encounter, client: Client | None, author: User) -> None:
    """Links the encounter to the person the worker named, or leaves it anonymous.

    Either way the name typed on the phone is erased.
    """
    if client:
        link(encounter, client, LinkOrigin.RECORDED, author)
    encounter.client_hint = ""
    encounter.save(update_fields=["client_hint"])
    if not client:
        AuditEntry.record(author, "discarded the name in", encounter)
