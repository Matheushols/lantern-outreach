"""Reading a CSV file into the staging area. Nothing is interpreted here."""

import csv
import io

from django.db import transaction

from lantern.migration.models import ImportBatch, StagingRow
from lantern.organization.models import Program, User

MOST_ROWS = 100_000


class Unreadable(Exception):
    """The file is not a table. The message can be shown."""


def read_table(content: bytes) -> tuple[list[str], list[tuple[int, dict[str, str]]]]:
    """Returns the columns, and the rows with the number that the spreadsheet shows."""
    if b"\x00" in content:
        raise Unreadable("This is not a CSV file. Save the spreadsheet as CSV first.")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252", errors="replace")  # what older versions of Excel write

    first_line = text.split("\n", 1)[0]
    separator = max(",;\t", key=first_line.count)
    try:
        lines = list(csv.reader(io.StringIO(text, newline=""), delimiter=separator, strict=True))
    except csv.Error as error:
        raise Unreadable(f"The file is damaged: {error}.") from error

    columns = [name.strip() for name in lines[0]] if lines else []
    if not columns or not all(columns) or len(set(columns)) < len(columns):
        raise Unreadable("The first row must have a different name for each column.")
    rows = []
    for number, line in enumerate(lines[1:], start=2):
        if not any(cell.strip() for cell in line):
            continue
        if len(line) > len(columns):
            raise Unreadable(f"Row {number} has more cells than the first row.")
        cells = [cell.strip() for cell in line] + [""] * (len(columns) - len(line))
        rows.append((number, dict(zip(columns, cells, strict=True))))
    if not rows:
        raise Unreadable("The file has no rows.")
    if len(rows) > MOST_ROWS:
        raise Unreadable(f"The file has more than {MOST_ROWS:,} rows. Divide it.")
    return columns, rows


@transaction.atomic
def stage(content: bytes, name: str, program: Program, author: User) -> ImportBatch:
    columns, rows = read_table(content)
    batch = ImportBatch.objects.create(
        name=name[:200], program=program, columns=columns, created_by=author
    )
    StagingRow.objects.bulk_create(
        (StagingRow(batch=batch, number=number, data=data) for number, data in rows),
        batch_size=1000,
    )
    return batch
