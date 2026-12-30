from datetime import date, datetime, timedelta
from time import perf_counter
from zoneinfo import ZoneInfo

from django.db import connection
from django.utils import timezone

from lantern.casework.life_cycle import close
from lantern.casework.models import Case
from lantern.clients.duplicates import merge
from lantern.clients.links import link, undo_link
from lantern.clients.models import LinkOrigin
from lantern.organization.models import (
    Area,
    OutcomeType,
    Program,
    Role,
    ServiceType,
    Shift,
    User,
)
from lantern.reporting.choices import Dimension, MeasureKind
from lantern.reporting.measures import Question, Scope, calculate
from tests.conftest import EncounterFactory, PersonFactory, StaffFactory


def ask(user: User, kind: MeasureKind, *group_by: Dimension, **changes: object) -> Question:
    today = timezone.localdate()
    period = {"first": today - timedelta(days=1), "last": today}
    return Question(kind=kind, scope=Scope.of(user), group_by=group_by, **{**period, **changes})


def test_p02_anonymous_encounters_are_never_people(
    encounter: EncounterFactory, person: PersonFactory, manager: User
) -> None:
    walter = person()
    for _ in range(2):
        link(encounter(), walter, LinkOrigin.RECORDED, manager)
    encounter()
    encounter(clientHint="Somebody")
    assert calculate(ask(manager, MeasureKind.ENCOUNTERS)).total == 4
    assert calculate(ask(manager, MeasureKind.DISTINCT_CLIENTS)).total == 1


def test_c02_undoing_a_link_takes_the_person_back(
    encounter: EncounterFactory, person: PersonFactory, manager: User
) -> None:
    made = link(encounter(), person(), LinkOrigin.RECOGNISED, manager)
    question = ask(manager, MeasureKind.DISTINCT_CLIENTS)
    assert calculate(question).total == 1
    undo_link(made, manager)
    assert calculate(question).total == 0


def test_merged_profiles_are_one_person(
    encounter: EncounterFactory, person: PersonFactory, manager: User
) -> None:
    john, jon = person("John"), person("Jon")
    for client in (john, jon):
        link(encounter(), client, LinkOrigin.RECOGNISED, manager)
    merge(jon, john, manager)
    assert calculate(ask(manager, MeasureKind.DISTINCT_CLIENTS)).total == 1


def test_services_count_units_and_encounters_count_once(
    encounter: EncounterFactory, manager: User, socks: ServiceType, food: ServiceType
) -> None:
    encounter(services=[{"type": socks.pk, "quantity": 2}, {"type": food.pk, "quantity": 1}])
    encounter()
    by_service = calculate(ask(manager, MeasureKind.SERVICES, Dimension.SERVICE))
    assert (by_service.total, by_service.cells) == (3, {("Food",): 1, ("Socks",): 2})
    encounters = calculate(ask(manager, MeasureKind.ENCOUNTERS, Dimension.SERVICE))
    assert encounters.cells == {("Food",): 1, ("None",): 1, ("Socks",): 1}
    assert (encounters.total, encounters.additive) == (2, False)
    filtered = ask(manager, MeasureKind.SERVICES, service=socks.pk)
    assert calculate(filtered).total == 2


def test_f09_the_shift_decides_the_day_and_the_month(
    program: Program, worker: User, manager: User, encounter: EncounterFactory
) -> None:
    here = ZoneInfo("America/Chicago")
    shift = Shift.start(program, worker, datetime(2027, 1, 31, 22, 0, tzinfo=here))
    encounter(shift=shift.pk, recordedAt=datetime(2027, 2, 1, 1, 30, tzinfo=here).isoformat())
    january = {"first": date(2027, 1, 1), "last": date(2027, 1, 31)}
    answer = calculate(ask(manager, MeasureKind.ENCOUNTERS, Dimension.MONTH, **january))
    assert answer.cells == {("2027-01",): 1}


def test_two_groupings(encounter: EncounterFactory, manager: User) -> None:
    harbor = Area.objects.create(name="Harbor")
    encounter(), encounter(area=harbor.pk), encounter(area=harbor.pk)
    answer = calculate(ask(manager, MeasureKind.ENCOUNTERS, Dimension.AREA, Dimension.STAFF))
    assert answer.cells == {("Harbor", "Rosa Lind"): 2, ("Old Rail Yard", "Rosa Lind"): 1}


def test_outcomes(case: Case, manager: User) -> None:
    housed = OutcomeType.objects.create(name="Housed")
    other = OutcomeType.objects.create(name="Moved away")
    close(case, housed, manager)
    assert calculate(ask(manager, MeasureKind.OUTCOMES)).total == 1
    assert calculate(ask(manager, MeasureKind.OUTCOMES, outcome=other.pk)).total == 0


def test_what_each_role_counts(
    encounter: EncounterFactory,
    staff: StaffFactory,
    other_program: Program,
    worker: User,
    case_manager: User,
    manager: User,
    executive: User,
    administrator: User,
) -> None:
    encounter()
    theo = staff(Role.OUTREACH_WORKER)
    stranger = staff(Role.PROGRAM_MANAGER, other_program)
    people = [worker, case_manager, manager, executive, theo, stranger, administrator]
    totals = [calculate(ask(person, MeasureKind.ENCOUNTERS)).total for person in people]
    assert totals == [1, 1, 1, 1, 0, 0, 0]


def test_a_quarter_with_50_000_encounters_takes_less_than_2_seconds(
    shift: Shift, area: Area, worker: User, manager: User, person: PersonFactory
) -> None:
    person()
    with connection.cursor() as cursor:
        cursor.execute(
            """
            -- The rows are valid. Checking 250,000 references would only make the test slow.
            SET LOCAL session_replication_role = replica;
            INSERT INTO outreach_encounter (id, shift_id, area_id, recorded_by_id, recorded_at,
                received_at, content_hash, note, client_hint, needs_follow_up)
            SELECT gen_random_uuid(), %s, %s, %s, now(), now(), '', '', '', false
            FROM generate_series(1, 50000);
            INSERT INTO clients_encounterlink (encounter_id, client_id, origin, linked_by_id,
                linked_at)
            SELECT e.id, c.id, 'recorded', %s, now() FROM outreach_encounter e, clients_client c;
            SET LOCAL session_replication_role = origin;
            ANALYZE outreach_encounter, clients_encounterlink;
            """,
            [shift.pk, area.pk, worker.pk, manager.pk],
        )
    for kind, expected in [(MeasureKind.ENCOUNTERS, 50_000), (MeasureKind.DISTINCT_CLIENTS, 1)]:
        start = perf_counter()
        answer = calculate(ask(manager, kind, Dimension.AREA, Dimension.MONTH))
        assert perf_counter() - start < 2
        assert answer.total == expected
