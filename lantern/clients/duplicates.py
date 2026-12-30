"""Profiles that may be the same person. The decision always belongs to a person."""

from django.db import connection, transaction

from lantern.clients.models import Client, ClientMerge, ClientStatus, ConsentScope
from lantern.clients.profiles import NotAllowed
from lantern.organization.models import AuditEntry, User

# Similar names, unless the birth dates say otherwise. With the same date, less is enough.
# A day and a month in the wrong order count as the same date.
FIND = """
INSERT INTO clients_duplicatepair (first_id, second_id, similarity, decision)
SELECT a.id, b.id, similarity(a.search_name, b.search_name), ''
FROM clients_client a
JOIN clients_client b ON a.id < b.id AND a.search_name %% b.search_name
WHERE a.status = ANY(%(statuses)s) AND b.status = ANY(%(statuses)s)
  AND CASE
      WHEN a.birth_date = b.birth_date
        OR to_char(a.birth_date, 'YYYYMMDD') = to_char(b.birth_date, 'YYYYDDMM') THEN true
      WHEN a.birth_date IS NULL OR b.birth_date IS NULL
        THEN similarity(a.search_name, b.search_name) >= 0.5
      ELSE false
  END
ON CONFLICT (first_id, second_id) DO NOTHING
"""


def find_duplicates() -> int:
    """Adds new pairs to the list. A pair that was already decided does not come back."""
    with connection.cursor() as cursor:
        cursor.execute(FIND, {"statuses": [ClientStatus.ACTIVE.value]})
        added: int = cursor.rowcount
    return added


@transaction.atomic
def merge(merged: Client, kept: Client, author: User) -> ClientMerge:
    """Makes one profile point to the other. Nothing moves and nothing is copied.

    When one of them was merged before, its final profile takes its place.
    """
    pair = _lock(merged, kept)
    merged, kept = (client.merged_into or client for client in pair)
    if merged == kept:
        raise NotAllowed("They are already the same profile.")
    if merged.status == ClientStatus.ACTIVE != kept.status:
        raise NotAllowed("Keep the profile that has a consent in force.")
    programs = [
        set(client.programs.model.objects.filter(clients__in=client.family()))
        for client in (merged, kept)
    ]
    if programs[0] != programs[1] and not kept.agreed_to(ConsentScope.SHARING):
        raise NotAllowed(
            "They belong to different programs, and the person did not agree to share the profile."
        )

    made = ClientMerge.objects.create(
        merged=merged, kept=kept, status_before=merged.status, merged_by=author
    )
    merged.merged_profiles.update(merged_into=kept)
    Client.objects.filter(pk=merged.pk).update(status=ClientStatus.MERGED, merged_into=kept)
    AuditEntry.record(author, "merged", made)
    return made


def _lock(*clients: Client) -> list[Client]:
    """Reads the profiles again, with one merge at a time in the whole system: they are rare."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext('lantern-merge'))")
    keys = [client.pk for client in clients]
    found = Client.objects.select_related("merged_into").in_bulk(keys)
    return [found[key] for key in keys]
