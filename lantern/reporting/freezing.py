"""Reports that were sent, and what changed since (section 10.1)."""

from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

from lantern.organization.models import Role, User
from lantern.reporting.choices import Dimension, MeasureKind
from lantern.reporting.measures import Answer, Question, Scope, calculate
from lantern.reporting.models import FrozenReport
from lantern.reporting.tables import Table, arrange


def freeze(question: Question, title: str, sent_to: str, author: User) -> FrozenReport:
    answer = calculate(question)
    return FrozenReport.objects.create(
        title=title,
        sent_to=sent_to,
        question=_write(question),
        cells=[[list(labels), value] for labels, value in answer.cells.items()],
        total=answer.total,
        additive=answer.additive,
        frozen_by=author,
    )


@dataclass(frozen=True)
class Comparison:
    sent: Table  # exactly what the funder received
    rows: list[tuple[tuple[str, ...], int, int, int]]  # labels, then, now, difference
    then: int
    now: int

    @property
    def difference(self) -> int:
        return self.now - self.then


def compare(report: FrozenReport) -> Comparison:
    question = read(report.question)
    cells = {tuple(labels): value for labels, value in report.cells}
    then = Answer(report.total, cells, report.additive)
    now = calculate(question)
    rows = [
        (labels, cells.get(labels, 0), now.cells.get(labels, 0))
        for labels in sorted(cells.keys() | now.cells.keys())
    ]
    return Comparison(
        sent=arrange(question, then, protected=True),
        rows=[(labels, old, new, new - old) for labels, old, new in rows],
        then=then.total,
        now=now.total,
    )


def readable_by(user: User) -> list[FrozenReport]:
    """Reports about programs that the user manages, all of them."""
    managed = set(user.programs(Role.PROGRAM_MANAGER).values_list("pk", flat=True))
    return [
        report
        for report in FrozenReport.objects.select_related("frozen_by")
        if programs_of(read(report.question)) <= managed
    ]


def programs_of(question: Question) -> set[int]:
    return {question.program} if question.program else set(question.scope.programs)


def _write(question: Question) -> dict[str, Any]:
    content = asdict(question)
    content["first"], content["last"] = question.first.isoformat(), question.last.isoformat()
    content["scope"] = {
        "programs": sorted(question.scope.programs),
        "own_programs": sorted(question.scope.own_programs),
        "author": question.scope.author,
    }
    return content


def read(content: dict[str, Any]) -> Question:
    scope = content["scope"]
    return Question(
        **{
            **content,
            "kind": MeasureKind(content["kind"]),
            "group_by": tuple(Dimension(name) for name in content["group_by"]),
            "first": date.fromisoformat(content["first"]),
            "last": date.fromisoformat(content["last"]),
            "scope": Scope(
                frozenset(scope["programs"]), frozenset(scope["own_programs"]), scope["author"]
            ),
        }
    )
