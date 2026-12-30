"""Reports that leave the building: marked, protected when needed, and safe to open."""

import csv
import io
from datetime import datetime

from django.utils import timezone
from openpyxl import Workbook

from lantern.organization.models import User
from lantern.reporting.tables import Table

NOT_SHOWN = "not shown"
type Cell = str | int


def as_text(value: str) -> str:
    """A spreadsheet runs a cell that begins like a formula. An apostrophe makes it text."""
    risky = value.lstrip()[:1] in {"=", "+", "-", "@"} or value[:1] in {"\t", "\r"}
    return f"'{value}" if risky else value


def lines(table: Table, user: User, now: datetime | None = None) -> list[list[Cell]]:
    when = timezone.localtime(now).strftime("%Y-%m-%d %H:%M")
    question = table.question
    heading: list[list[Cell]] = [
        [f"{table.measure}, {question.first} to {question.last}"],
        [f"Exported by {user} on {when}"],
    ]
    if table.protected:
        heading.append(["Counts that could identify someone are not shown"])
    body: list[list[Cell]] = [
        [*labels, NOT_SHOWN if value is None else value] for labels, value in table.rows
    ]
    empty = [""] * max(0, len(table.headers) - 1)
    total: list[Cell] = [
        *(["Total", *empty] if table.headers else []),
        NOT_SHOWN if table.total is None else table.total,
    ]
    return [*heading, [], [*table.headers, table.measure], *body, total]


def to_csv(rows: list[list[Cell]]) -> bytes:
    output = io.StringIO()
    writer = csv.writer(output)
    for row in rows:
        writer.writerow([as_text(cell) if isinstance(cell, str) else cell for cell in row])
    return output.getvalue().encode("utf-8-sig")  # the mark tells Excel about the accents


def to_excel(rows: list[list[Cell]]) -> bytes:
    book = Workbook()
    sheet = book.active or book.create_sheet()
    sheet.title = "Report"
    for number, row in enumerate(rows, start=1):
        for column, value in enumerate(row, start=1):
            cell = sheet.cell(number, column, value)
            if isinstance(value, str):
                cell.data_type = "s"  # text, even when it begins with an equals sign
    output = io.BytesIO()
    book.save(output)
    return output.getvalue()
