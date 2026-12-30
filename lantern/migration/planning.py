"""What an import would do, before anything is saved."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid5

from lantern.clients.names import normalise
from lantern.migration.models import ImportBatch
from lantern.outreach.models import Encounter

NAMESPACE = UUID("6d0f7e0c-6e8b-4d0e-9a55-1f1c2f1b6f2e")


@dataclass(frozen=True)
class PlannedEncounter:
    """The identifier comes from the content, not from the file or the position of the row.

    So a file imported again, or corrected and imported again, adds only what is new. Two equal
    rows in one file are two encounters.
    """

    id: UUID
    row: int
    content: dict[str, Any]

    @property
    def person(self) -> tuple[str, str | None] | None:
        name = normalise(self.content["name"])
        return (name, self.content["birth_date"]) if name else None


def planned(batch: ImportBatch) -> Iterator[PlannedEncounter]:
    seen: Counter[str] = Counter()
    rows = batch.rows.filter(problems=[]).order_by("number")
    for number, content in ((row.number, row.content or {}) for row in rows):
        key = json.dumps([batch.program_id, content], sort_keys=True)
        yield PlannedEncounter(uuid5(NAMESPACE, f"{key}#{seen[key]}"), number, content)
        seen[key] += 1


@dataclass(frozen=True)
class Preview:
    read: int
    problems: int
    encounters: int
    already_here: int
    people: int
    months: list[tuple[str, int, int]]  # month, encounters, units given

    @property
    def new(self) -> int:
        return self.encounters - self.already_here


def preview(batch: ImportBatch) -> Preview:
    plan = list(planned(batch))
    encounters: Counter[str] = Counter()
    units: Counter[str] = Counter()
    for item in plan:
        month = item.content["date"][:7]
        encounters[month] += 1
        units[month] += sum(quantity for _, quantity in item.content["services"])
    known = Encounter.objects.filter(pk__in=[item.id for item in plan])
    read = batch.rows.count()
    return Preview(
        read=read,
        problems=read - len(plan),
        encounters=len(plan),
        already_here=known.count(),
        people=len({item.person for item in plan} - {None}),
        months=[(month, encounters[month], units[month]) for month in sorted(encounters)],
    )
