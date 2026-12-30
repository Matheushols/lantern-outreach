from dataclasses import dataclass

from lantern.reporting.choices import MeasureKind
from lantern.reporting.measures import Question, Scope, calculate
from lantern.reporting.models import ContractTarget


@dataclass(frozen=True)
class Progress:
    target: ContractTarget
    reached: int

    @property
    def percent(self) -> float:
        return round(100 * self.reached / self.target.target, 1)


def progress(target: ContractTarget) -> Progress:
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
    return Progress(target, calculate(question).total)
