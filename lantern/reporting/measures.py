"""The only place where anything is counted (R15). Everything else asks here."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from django.db.models import Count, F, Q, QuerySet, Sum
from django.db.models.functions import Coalesce, TruncMonth

from lantern.casework.models import Case, CaseStatus
from lantern.clients.models import EncounterLink
from lantern.organization.models import OfficeRole, Program, Role, User
from lantern.outreach.models import Encounter, ServiceGiven
from lantern.reporting.choices import Dimension, MeasureKind


@dataclass(frozen=True)
class Scope:
    """Whose work a person may count: whole programs, and their own work in others."""

    programs: frozenset[int]
    own_programs: frozenset[int] = frozenset()
    author: int | None = None

    @classmethod
    def of(cls, user: User) -> Scope:
        if OfficeRole.EXECUTIVE in user.roles:
            return cls(frozenset(Program.objects.values_list("pk", flat=True)))
        whole = user.programs(Role.CASE_MANAGER, Role.PROGRAM_MANAGER)
        own = user.programs(Role.OUTREACH_WORKER)
        return cls(
            frozenset(whole.values_list("pk", flat=True)),
            frozenset(own.values_list("pk", flat=True)),
            user.pk,
        )

    def condition(self, program: str, author: str) -> Q:
        own = Q(**{f"{program}__in": self.own_programs, author: self.author})
        return Q(**{f"{program}__in": self.programs}) | own


@dataclass(frozen=True)
class Question:
    kind: MeasureKind
    first: date
    last: date
    scope: Scope
    group_by: tuple[Dimension, ...] = ()
    program: int | None = None
    area: int | None = None
    service: int | None = None
    outcome: int | None = None


@dataclass(frozen=True)
class Answer:
    total: int
    cells: Mapping[tuple[str, ...], int] = field(default_factory=dict)
    # False when the same thing may count in two cells, so that they do not add up to the total.
    additive: bool = True


@dataclass(frozen=True)
class _Source:
    """How one kind of measure reads the database."""

    rows: QuerySet[Any]
    count: Any
    paths: Mapping[Dimension, Any]


def calculate(question: Question) -> Answer:
    source = _source(question)
    total = source.rows.aggregate(total=source.count)["total"] or 0
    if not question.group_by:
        return Answer(total)

    keys = {f"group_{index}": source.paths[name] for index, name in enumerate(question.group_by)}
    rows = source.rows.order_by().annotate(**keys).values(*keys).annotate(total=source.count)
    cells: dict[tuple[str, ...], int] = {}
    for row in rows:
        label = tuple(_label(row[key]) for key in keys)
        cells[label] = cells.get(label, 0) + (row["total"] or 0)
    return Answer(total, dict(sorted(cells.items())), _adds_up(question))


def _adds_up(question: Question) -> bool:
    match question.kind:
        case MeasureKind.DISTINCT_CLIENTS:
            return False  # the same person may appear in two areas or months
        case MeasureKind.ENCOUNTERS:
            return Dimension.SERVICE not in question.group_by  # one encounter, many services
        case _:
            return True


def _label(value: object) -> str:
    if value is None:
        return "None"
    return value.strftime("%Y-%m") if isinstance(value, date) else str(value)


def _source(question: Question) -> _Source:
    if question.kind == MeasureKind.OUTCOMES:
        return _cases(question)

    rows: QuerySet[Any]
    match question.kind:
        case MeasureKind.ENCOUNTERS:
            prefix, rows = "", Encounter.objects.all()
            count: Any = Count("pk", distinct=True)
        case MeasureKind.SERVICES:
            prefix, rows = "encounter__", ServiceGiven.objects.all()
            count = Sum("quantity")
        case _:
            # Anonymous encounters have no link, so they can never count as people (R16).
            prefix, rows = "encounter__", EncounterLink.objects.filter(undone_at=None)
            count = Count(Coalesce("client__merged_into", "client"), distinct=True)

    shift = f"{prefix}shift__"
    service = "type" if question.kind == MeasureKind.SERVICES else f"{prefix}services__type"
    conditions = {
        # The shift decides the day (R04).
        f"{shift}service_date__range": (question.first, question.last),
        f"{shift}program": question.program,
        f"{prefix}area": question.area,
        service: question.service,
    }
    chosen = {name: value for name, value in conditions.items() if value is not None}
    allowed = question.scope.condition(f"{shift}program", f"{prefix}recorded_by")
    paths = {
        Dimension.PROGRAM: F(f"{shift}program__name"),
        Dimension.AREA: F(f"{prefix}area__name"),
        Dimension.SERVICE: F(f"{service}__name"),
        Dimension.MONTH: TruncMonth(f"{shift}service_date"),
        Dimension.STAFF: F(f"{prefix}recorded_by__display_name"),
    }
    return _Source(rows.filter(allowed, **chosen), count, paths)


def _cases(question: Question) -> _Source:
    """Cases have no area and no service. A filter by them finds nothing, instead of everything."""
    if question.area or question.service:
        rows: QuerySet[Case] = Case.objects.none()
    else:
        rows = Case.objects.filter(
            question.scope.condition("program", "manager"),
            status=CaseStatus.CLOSED,
            closed_at__date__range=(question.first, question.last),
        )
    if question.program:
        rows = rows.filter(program=question.program)
    if question.outcome:
        rows = rows.filter(outcome=question.outcome)
    paths = {
        Dimension.PROGRAM: F("program__name"),
        Dimension.MONTH: TruncMonth("closed_at"),
        Dimension.STAFF: F("manager__display_name"),
    }
    return _Source(rows, Count("pk"), paths)
