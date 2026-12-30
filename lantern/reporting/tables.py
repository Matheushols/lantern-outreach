from __future__ import annotations

from dataclasses import dataclass

from lantern.reporting.measures import Question, calculate


@dataclass(frozen=True)
class Table:
    """An answer ready to be shown, printed or exported. Always the same numbers (P01)."""

    question: Question
    headers: list[str]
    rows: list[tuple[tuple[str, ...], int]]
    total: int

    @property
    def measure(self) -> str:
        return self.question.kind.label


def table_for(question: Question) -> Table:
    answer = calculate(question)
    headers = [dimension.label for dimension in question.group_by]
    return Table(question, headers, list(answer.cells.items()), answer.total)
