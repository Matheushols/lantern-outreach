from __future__ import annotations

from dataclasses import dataclass

from lantern.organization.models import OfficeRole, User
from lantern.reporting.measures import Answer, Question, calculate
from lantern.reporting.privacy import protect, protect_one


@dataclass(frozen=True)
class Table:
    """An answer ready to be shown, printed or exported. Always the same numbers (P01)."""

    question: Question
    headers: list[str]
    rows: list[tuple[tuple[str, ...], int | None]]
    total: int | None
    protected: bool

    @property
    def measure(self) -> str:
        return self.question.kind.label

    @property
    def highest(self) -> int:
        """The length of the bars. Only what is shown counts, so it reveals nothing."""
        return max((value for _, value in self.rows if value), default=1)

    @property
    def hides(self) -> bool:
        return self.total is None or any(value is None for _, value in self.rows)


def needs_protection(user: User) -> bool:
    """Only people who may open the profiles see small numbers about them (R17)."""
    return OfficeRole.EXECUTIVE in user.roles


def table_for(question: Question, *, protected: bool) -> Table:
    return arrange(question, calculate(question), protected=protected)


def arrange(question: Question, answer: Answer, *, protected: bool) -> Table:
    headers = [dimension.label for dimension in question.group_by]
    cells: dict[tuple[str, ...], int | None] = dict(answer.cells)
    total: int | None = answer.total
    if protected and answer.cells:
        cells, total = protect(answer.cells)
        if not answer.additive:
            total = None if None in cells.values() else answer.total
    elif protected:
        total = protect_one(answer.total)
    return Table(question, headers, list(cells.items()), total, protected)
