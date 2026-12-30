"""Turning an approved import into encounters and profiles."""

from __future__ import annotations

from datetime import date, datetime, time

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from lantern.clients.models import (
    Client,
    ClientMerge,
    ClientStatus,
    Consent,
    EncounterLink,
    LinkOrigin,
)
from lantern.clients.names import normalise
from lantern.migration.models import (
    ImportBatch,
    ImportedClient,
    ImportedEncounter,
    ImportedShift,
)
from lantern.migration.planning import PlannedEncounter, planned
from lantern.organization.models import AuditEntry, Program, Shift, User
from lantern.outreach.models import Encounter, EncounterRevision, ServiceGiven

NOON = time(12)
type Person = tuple[str, str | None]


class NotLoaded(Exception):
    """The batch is not ready for this step. The message can be shown."""


@transaction.atomic
def load(
    batch: ImportBatch, expected_rows: int, approver: User, *, leave_out_problems: bool = False
) -> int:
    """Saves the valid rows that are not here yet, and returns how many."""
    batch = lock(batch)
    if batch.status != ImportBatch.Status.CHECKED:
        raise NotLoaded("Only a checked file can be loaded.")
    read = batch.rows.count()
    if expected_rows != read:
        raise NotLoaded(f"The spreadsheet has {expected_rows} rows, but {read} were read.")
    if batch.rows.exclude(problems=[]).exists() and not leave_out_problems:
        raise NotLoaded("There are rows with problems. Correct the file or confirm they stay out.")

    plan = list(planned(batch))
    known = set(
        Encounter.objects.filter(pk__in=[item.id for item in plan]).values_list("pk", flat=True)
    )
    new = [item for item in plan if item.id not in known]
    shifts = _shifts(batch.program, {item.content["date"] for item in new})
    clients = _clients(batch, new)

    Encounter.objects.bulk_create(
        (
            Encounter(
                id=item.id,
                shift=shifts[item.content["date"]],
                area_id=item.content["area"],
                recorded_by=approver,
                recorded_at=shifts[item.content["date"]].starts_at,
                content_hash=item.id.hex,
                note=item.content["note"],
            )
            for item in new
        ),
        batch_size=1000,
    )
    ServiceGiven.objects.bulk_create(
        (
            ServiceGiven(encounter_id=item.id, type_id=service, quantity=quantity)
            for item in new
            for service, quantity in item.content["services"]
        ),
        batch_size=1000,
    )
    EncounterLink.objects.bulk_create(
        (
            EncounterLink(
                encounter_id=item.id,
                client=clients[item.person],
                origin=LinkOrigin.IMPORTED,
                linked_by=approver,
            )
            for item in new
            if item.person in clients
        ),
        batch_size=1000,
    )
    ImportedEncounter.objects.bulk_create(
        (ImportedEncounter(batch=batch, encounter_id=item.id, row_number=item.row) for item in new),
        batch_size=1000,
    )
    batch.status, batch.approved_by = ImportBatch.Status.LOADED, approver
    batch.loaded_at = timezone.now()
    batch.save()
    AuditEntry.record(approver, f"loaded {len(new)} encounters from", batch)
    return len(new)


def _shifts(program: Program, days: set[str]) -> dict[str, Shift]:
    known = ImportedShift.objects.filter(program=program, day__in=days).select_related("shift")
    shifts = {found.day.isoformat(): found.shift for found in known}
    for text in sorted(days - shifts.keys()):
        day = date.fromisoformat(text)
        noon = timezone.make_aware(datetime.combine(day, NOON))
        shifts[text] = Shift.objects.create(
            program=program, starts_at=noon, ended_at=noon, service_date=day
        )
        ImportedShift.objects.create(shift=shifts[text], program=program, day=day)
    return shifts


def _clients(batch: ImportBatch, plan: list[PlannedEncounter]) -> dict[Person | None, Client]:
    """One restricted profile for each name and birth date: consent cannot be invented.

    A profile that already existed in the system is never reused, because equal names are not
    enough. The list of possible duplicates is where a person decides that.
    """
    known = ImportedClient.objects.filter(program=batch.program).select_related("client")
    clients: dict[Person | None, Client] = {}
    withdrawn = set()
    for found in known:
        birth_date = found.birth_date.isoformat() if found.birth_date else None
        person = (found.search_name, birth_date)
        clients[person] = found.client
        if found.client.status == ClientStatus.WITHDRAWN:
            withdrawn.add(person)
    for item in plan:
        if item.person and item.person not in clients:
            clients[item.person] = _create(batch, item.content["name"], item.person)
    # After a withdrawal nothing new is linked (R09).
    return {person: client for person, client in clients.items() if person not in withdrawn}


def _create(batch: ImportBatch, name: str, person: Person) -> Client:
    client = Client.objects.create(
        display_name=name, birth_date=person[1], status=ClientStatus.RESTRICTED
    )
    client.programs.add(batch.program)
    ImportedClient.objects.create(
        batch=batch,
        client=client,
        program=batch.program,
        search_name=normalise(name),
        birth_date=person[1],
    )
    return client


@transaction.atomic
def sign_off(batch: ImportBatch, author: User) -> None:
    """The manager accepts the result. The staging area has personal data, so it is deleted."""
    batch = lock(batch)
    if batch.status != ImportBatch.Status.LOADED:
        raise NotLoaded("Only a loaded file can be signed off.")
    batch.rows.all().delete()
    batch.mapping = {}
    batch.status = ImportBatch.Status.SIGNED
    batch.save()
    AuditEntry.record(author, "signed off", batch)


@transaction.atomic
def undo(batch: ImportBatch, author: User) -> None:
    """Removes what the batch created and nothing else, while nobody has worked on it."""
    batch = lock(batch)
    if batch.status != ImportBatch.Status.LOADED:
        raise NotLoaded("Only a loaded file that was not signed off can be undone.")
    encounters = Encounter.objects.filter(pk__in=batch.encounters.values("encounter"))
    links = EncounterLink.objects.filter(encounter__in=encounters)
    clients = Client.objects.filter(pk__in=batch.clients.values("client"))
    edited = [
        EncounterRevision.objects.filter(encounter__in=encounters),
        links.exclude(origin=LinkOrigin.IMPORTED, undone_at=None),
        clients.exclude(status=ClientStatus.RESTRICTED),
        Consent.objects.filter(client__in=clients),
        ClientMerge.objects.filter(Q(kept__in=clients) | Q(merged__in=clients)),
    ]
    if any(work.exists() for work in edited):
        raise NotLoaded("Someone already worked on these records. Correct them one by one.")

    shifts = set(encounters.values_list("shift", flat=True))
    links.delete()
    encounters.delete()
    # A later file may have added encounters of the same people. Those profiles stay.
    clients.filter(links=None).delete()
    Shift.objects.filter(pk__in=shifts, encounters=None).delete()
    batch.status = ImportBatch.Status.UNDONE
    batch.save(update_fields=["status"])
    AuditEntry.record(author, "undid", batch)


def lock(batch: ImportBatch) -> ImportBatch:
    """One import at a time in each program, so that the same person is not created twice."""
    Program.objects.select_for_update().get(pk=batch.program_id)
    return ImportBatch.objects.select_for_update().get(pk=batch.pk)
