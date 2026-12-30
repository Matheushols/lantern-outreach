"""Understanding the rows. A row with a problem is listed, never guessed."""

import re
from collections.abc import Iterator
from datetime import date, datetime
from typing import Any

from django.db import transaction
from django.utils import timezone

from lantern.clients.names import normalise
from lantern.migration.models import ImportBatch, StagingRow
from lantern.organization.models import Area, ServiceType

FIELDS = {
    "date": "Date",
    "area": "Area",
    "services": "What was given",
    "quantity": "Quantity",
    "name": "Name of the person",
    "birth_date": "Birth date",
    "note": "Note",
}
REQUIRED = {"date", "area"}
DATE_FORMATS = {
    "%Y-%m-%d": "2025-12-31",
    "%m/%d/%Y": "12/31/2025 (month first)",
    "%d/%m/%Y": "31/12/2025 (day first)",
}


class Problem(Exception):
    """Something in one cell. The first argument is the field, the second the explanation."""


def words_of(text: str) -> list[str]:
    """Several services in one cell, separated by commas, semicolons, bars or plus signs."""
    return [word.strip() for word in re.split(r"[,;/|+]", text) if word.strip()]


def old_words(batch: ImportBatch) -> dict[str, list[str]]:
    """The areas and services written in the file, each different word once."""
    columns = batch.mapping["columns"]
    areas, services = set(), set()
    for data in batch.rows.values_list("data", flat=True):
        areas.add(data[columns["area"]])
        if columns.get("services"):
            services.update(words_of(data[columns["services"]]))
    return {"area": sorted(areas - {""}), "services": sorted(services)}


def same_words(batch: ImportBatch) -> dict[str, dict[str, int]]:
    """Old words that are the name of something in the lists, apart from capitals and accents."""
    areas = {normalise(area.name): area.pk for area in Area.objects.all()}
    services = {normalise(service.name): service.pk for service in ServiceType.objects.all()}
    words = old_words(batch)
    return {
        "area": {w: areas[normalise(w)] for w in words["area"] if normalise(w) in areas},
        "services": {
            w: services[normalise(w)] for w in words["services"] if normalise(w) in services
        },
    }


@transaction.atomic
def check(batch: ImportBatch) -> None:
    rows = list(batch.rows.all())
    for row in rows:
        row.content, row.problems = _understand(row, batch.mapping)
    StagingRow.objects.bulk_update(rows, ["content", "problems"], batch_size=500)
    batch.status = ImportBatch.Status.CHECKED
    batch.save(update_fields=["status"])


def _understand(
    row: StagingRow, mapping: dict[str, Any]
) -> tuple[dict[str, Any] | None, list[list[str]]]:
    columns: dict[str, str] = mapping["columns"]
    cells = {field: row.data[columns[field]] if columns.get(field) else "" for field in FIELDS}
    content: dict[str, Any] = {}
    problems = []
    for field, read in [
        ("date", _date),
        ("area", _area),
        ("services", _services),
        ("name", _name),
        ("birth_date", _birth_date),
        ("note", _note),
    ]:
        try:
            content[field] = read(cells, mapping)
        except Problem as problem:
            where, explanation = problem.args
            problems.append([columns.get(where, ""), explanation])
    return (None if problems else content), problems


def _day(field: str, text: str, mapping: dict[str, Any]) -> date:
    try:
        day = datetime.strptime(text, mapping["date_format"]).date()  # noqa: DTZ007
    except ValueError:
        raise Problem(field, f"“{text}” is not a possible date in the chosen format") from None
    if not date(1900, 1, 1) <= day <= timezone.localdate():
        raise Problem(field, f"“{text}” is in the future or too long ago")
    return day


def _date(cells: dict[str, str], mapping: dict[str, Any]) -> str:
    if not cells["date"]:
        raise Problem("date", "The date is missing")
    return _day("date", cells["date"], mapping).isoformat()


def _birth_date(cells: dict[str, str], mapping: dict[str, Any]) -> str | None:
    if not cells["birth_date"]:
        return None
    if not cells["name"]:
        raise Problem("birth_date", "There is a birth date without a name")
    return _day("birth_date", cells["birth_date"], mapping).isoformat()


def _area(cells: dict[str, str], mapping: dict[str, Any]) -> int:
    if not cells["area"]:
        raise Problem("area", "The area is missing")
    area: int | None = mapping["words"]["area"].get(cells["area"])
    if area is None:
        raise Problem("area", f"“{cells['area']}” has no area in the list")
    return area


def _services(cells: dict[str, str], mapping: dict[str, Any]) -> list[list[int]]:
    words = words_of(cells["services"])
    quantity = 1
    if cells["quantity"]:
        if not re.fullmatch(r"[0-9]{1,2}", cells["quantity"]) or int(cells["quantity"]) == 0:
            raise Problem("quantity", f"“{cells['quantity']}” is not a number from 1 to 99")
        quantity = int(cells["quantity"])
        if len(words) != 1 and quantity > 1:
            raise Problem("quantity", "The quantity could belong to more than one service")
    found = dict(_known_services(words, mapping))
    return [[service, quantity] for service in sorted(found)]


def _known_services(words: list[str], mapping: dict[str, Any]) -> Iterator[tuple[int, str]]:
    for word in words:
        service = mapping["words"]["services"].get(word)
        if service is None:
            raise Problem("services", f"“{word}” has no type of service in the list")
        yield service, word


def _name(cells: dict[str, str], mapping: dict[str, Any]) -> str:
    if len(cells["name"]) > 100:
        raise Problem("name", "The name has more than 100 characters")
    if cells["name"] and not normalise(cells["name"]):
        raise Problem("name", "The name has no letters")
    return cells["name"]


def _note(cells: dict[str, str], mapping: dict[str, Any]) -> str:
    if len(cells["note"]) > 500:
        raise Problem("note", "The note has more than 500 characters")
    return cells["note"]
