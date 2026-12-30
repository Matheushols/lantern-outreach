"""Connecting an encounter to a person who agreed to it (R08)."""

from django.db import IntegrityError, transaction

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
