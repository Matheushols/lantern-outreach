from dataclasses import dataclass

from lantern.reporting.choices import MeasureKind
from lantern.reporting.measures import Question, Scope
from lantern.reporting.models import ContractTarget
from lantern.reporting.tables import table_for


@dataclass(frozen=True)
class Progress:
    target: ContractTarget
    reached: int | None  # None when it is too small to be shown

    @property
    def percent(self) -> float | None:
        return None if self.reached is None else round(100 * self.reached / self.target.target, 1)


def progress(target: ContractTarget, *, protected: bool) -> Progress:
    """Counts the whole program, whoever is asking."""
    measure = target.measure
    question = Question(
        kind=MeasureKind(measure.kind),
        first=target.starts_on,
        last=target.ends_on,
        scope=Scope(frozenset({target.program_id})),
        area=measure.area_id,
        service=measure.service_id,
        outcome=measure.outcome_id,
    )
    return Progress(target, table_for(question, protected=protected).total)
