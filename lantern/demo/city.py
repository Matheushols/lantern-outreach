"""The fictional city of Lakeport, with the numbers of the worked example.

The history has 374 encounters with 175 different people. The night has 38 encounters: 14 of them
with 12 people, 5 of whom were not seen before. Together, 412 encounters and 180 people.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from random import Random
from typing import Any
from uuid import uuid4

from django.db import transaction
from django.utils import timezone

from lantern.casework.life_cycle import assign, close, lose_contact, open_case
from lantern.casework.models import Case, CaseNote, Goal, Referral, Task
from lantern.clients.duplicates import find_duplicates
from lantern.clients.links import link, settle_hint
from lantern.clients.models import Client, Consent, ConsentScope, LinkOrigin
from lantern.clients.profiles import create_profile
from lantern.demo.people import invent
from lantern.migration.reading import stage
from lantern.organization.models import (
    Area,
    Membership,
    OfficeRole,
    OutcomeType,
    Partner,
    Program,
    Role,
    ServiceType,
    Shift,
    User,
)
from lantern.outreach.content import EncounterData
from lantern.outreach.models import Encounter
from lantern.outreach.sync import store
from lantern.reporting.choices import MeasureKind
from lantern.reporting.models import ContractTarget, Measure, SavedReport

NIGHTS_BEFORE = 18
ENCOUNTERS_BEFORE = 374
PEOPLE_BEFORE = 175
NEW_PEOPLE = 5
RETURNING_PEOPLE = 7
AREAS_OF_THE_NIGHT = {"Harbor": 16, "Mill District": 11, "Old Rail Yard": 7, "Eastgate": 4}
BLANKET_NOTE = "Man with a grey dog. Asked how to find a room."

STAFF: list[tuple[str, str, dict[str, Role] | OfficeRole]] = [
    ("rosa", "Rosa Lind", {"Night Outreach": Role.OUTREACH_WORKER}),
    ("theo", "Theo Park", {"Night Outreach": Role.OUTREACH_WORKER}),
    (
        "ines",
        "Ines Moore",
        {"Night Outreach": Role.CASE_MANAGER, "Housing Support": Role.CASE_MANAGER},
    ),
    (
        "paul",
        "Paul Grant",
        {"Night Outreach": Role.PROGRAM_MANAGER, "Housing Support": Role.PROGRAM_MANAGER},
    ),
    ("helen", "Helen Voss", OfficeRole.EXECUTIVE),
    ("sam", "Sam Ortega", OfficeRole.ADMINISTRATOR),
]

OLD_SHEET = """Date,Zone,Given,Qty,Client,DOB,Comments
03/04/2025,Harbor,Socks,2,Ruth Calloway,07/19/1970,
03/04/2025,harbor,Food,,,,Slept near the pier
03/04/2025,Old Rail Yard,Blanket; Water,,Ruth Calloway,07/19/1970,
03/05/2025,Rail yard,Socks,1,Tobias Wren,,
03/05/2025,Mill District,Food,,,,
02/30/2025,Mill District,Food,,,,Date copied from the notebook
03/06/2025,Eastgate,Water,many,,,
03/06/2025,Eastgate,Water,1,Tobias Wren,,
"""


@dataclass(frozen=True)
class City:
    users: dict[str, User]
    program: Program
    night: Shift
    records: list[dict[str, Any]]  # what the phones recorded on that night
    people: dict[str, Client]  # the person of each record that is not anonymous


@transaction.atomic
def build(night: date, password_for: Callable[[str], str]) -> City:
    """Everything up to the end of the night, whose records are still on the phones."""
    chance = Random(19)  # noqa: S311 - the same city every time, nothing secret
    programs = {name: Program.objects.create(name=name) for name in _programs()}
    program = programs["Night Outreach"]
    users = _staff(programs, password_for)
    _lists()

    invented = invent(PEOPLE_BEFORE + NEW_PEOPLE, chance)
    people = [_person(users["ines"], program, *details) for details in invented]
    seen, new = people[:PEOPLE_BEFORE], people[PEOPLE_BEFORE:]
    _history(program, users, seen, night, chance)

    shift = _shift(program, users, night)
    returning = seen[:RETURNING_PEOPLE]
    recognised = [*returning, *new, *returning[:2]]  # two people were seen twice
    records = _night(shift, users["rosa"], recognised, chance)
    by_name = {person.display_name: person for person in recognised}
    named = {r["id"]: by_name[r["clientHint"]] for r in records if r["clientHint"]}

    _contract(program, night)
    return City(users, program, shift, records, named)


def finish(city: City) -> None:
    """The phones synced and the office went on working."""
    for record in city.records:
        store(EncounterData.read(record), city.users["rosa"])
    settle(city)
    _office(city)


def settle(city: City) -> None:
    """The case manager confirms who the people named by the worker are."""
    for encounter in Encounter.objects.filter(pk__in=city.people):
        settle_hint(encounter, city.people[str(encounter.pk)], city.users["ines"])


def _programs() -> list[str]:
    return ["Night Outreach", "Housing Support"]


def _staff(programs: dict[str, Program], password_for: Callable[[str], str]) -> dict[str, User]:
    users = {}
    for username, name, role in STAFF:
        office = role if isinstance(role, OfficeRole) else ""
        user = User.objects.create_user(
            username, password_for(username), display_name=name, office_role=office
        )
        if not isinstance(role, OfficeRole):
            for program, member in role.items():
                Membership.objects.create(user=user, program=programs[program], role=member)
        users[username] = user
    return users


def _lists() -> None:
    services = ["Socks", "Food", "Water", "Blanket", "Naloxone", "Hygiene kit", "Conversation"]
    for position, name in enumerate(services):
        ServiceType.objects.create(name=name, position=position)
    for column, name in enumerate(AREAS_OF_THE_NIGHT):
        west = 10 + column / 10  # in the North Sea, where nobody sleeps rough
        ring = [[west, 55], [west + 0.1, 55], [west + 0.1, 55.1], [west, 55.1], [west, 55]]
        Area.objects.create(name=name, boundary={"type": "Polygon", "coordinates": [ring]})
    for name in ["Lakeport Clinic", "Second Street Shelter", "Legal Aid Lakeport"]:
        Partner.objects.create(name=name)
    for name in ["Moved to permanent housing", "Moved to a shelter", "Contact lost"]:
        OutcomeType.objects.create(name=name)


def _person(author: User, program: Program, name: str, born: date, needs: str) -> Client:
    return create_profile(
        Client(display_name=name, birth_date=born, basic_needs=needs),
        program=program,
        scopes=[ConsentScope.PROFILE, ConsentScope.SHARING],
        method=Consent.Method.SPOKEN,
        author=author,
    )


def _shift(program: Program, users: dict[str, User], day: date) -> Shift:
    starts = timezone.make_aware(datetime.combine(day, time(22)))
    shift = Shift.start(program, users["rosa"], starts)
    shift.workers.add(users["theo"])
    shift.ended_at = starts + timedelta(hours=7)
    shift.save(update_fields=["ended_at"])
    return shift


def _record(shift: Shift, author: User, area: Area, minute: int, chance: Random) -> dict[str, Any]:
    """An encounter as the phone writes it."""
    services = list(ServiceType.objects.all())
    given = chance.sample(services, chance.choice([1, 1, 2, 3]))
    return {
        "id": str(uuid4()),
        "shift": shift.pk,
        "area": area.pk,
        "recordedBy": author.pk,
        "recordedAt": (shift.starts_at + timedelta(minutes=minute)).isoformat(),
        "services": [{"type": s.pk, "quantity": chance.choice([1, 1, 1, 2])} for s in given],
        "note": "",
        "clientHint": "",
        "followUp": False,
        "referral": None,
    }


def _history(
    program: Program, users: dict[str, User], people: list[Client], night: date, chance: Random
) -> None:
    areas = list(Area.objects.all())
    shifts = [
        _shift(program, users, night - timedelta(days=days)) for days in range(NIGHTS_BEFORE, 0, -1)
    ]
    # Everyone was seen at least once, and some of them again.
    visits: list[Client | None] = [*people, *chance.sample(people, 60)]
    visits += [None] * (ENCOUNTERS_BEFORE - len(visits))
    chance.shuffle(visits)
    for index, person in enumerate(visits):
        author = users[chance.choice(["rosa", "theo"])]
        shift = shifts[index % len(shifts)]
        record = _record(shift, author, chance.choice(areas), chance.randrange(400), chance)
        encounter = store(EncounterData.read(record), author)
        if person:
            link(encounter, person, LinkOrigin.RECOGNISED, users["ines"])


def _night(
    shift: Shift, author: User, recognised: list[Client], chance: Random
) -> list[dict[str, Any]]:
    records = []
    areas = {area.name: area for area in Area.objects.all()}
    places = [areas[name] for name, count in AREAS_OF_THE_NIGHT.items() for _ in range(count)]
    for index, area in enumerate(places):
        records.append(_record(shift, author, area, 10 * index, chance))
    for record, person in zip(records, recognised, strict=False):
        record["clientHint"] = person.display_name
    # The man who comes to the office the next day (section 15.3).
    blanket = next(r for r in records if r["area"] == areas["Old Rail Yard"].pk)
    blanket["note"], blanket["followUp"] = BLANKET_NOTE, True
    blanket["services"] = [{"type": ServiceType.objects.get(name="Blanket").pk, "quantity": 1}]
    return records


def _contract(program: Program, night: date) -> None:
    for name, kind, target in [
        ("Encounters", MeasureKind.ENCOUNTERS, 600),
        ("Distinct people", MeasureKind.DISTINCT_CLIENTS, 240),
    ]:
        ContractTarget.objects.create(
            name=f"City contract, {name.lower()}",
            program=program,
            measure=Measure.objects.create(name=name, kind=kind),
            target=target,
            starts_on=night - timedelta(days=NIGHTS_BEFORE),
            ends_on=night + timedelta(days=71),
        )


def _office(city: City) -> None:
    ines, paul = city.users["ines"], city.users["paul"]
    now, today = timezone.now(), timezone.localdate()
    Shift.start(city.program, city.users["rosa"], now).workers.add(city.users["theo"])

    clients = list(Client.objects.order_by("pk")[:6])
    cases = [open_case(client, city.program, paul) for client in clients]
    for case in cases[1:]:  # the first one still waits for a case manager
        assign(case, ines, paul)
    for case, title, days in zip(
        cases[1:4],
        ["Call the shelter about a room", "Go with them to the clinic", "Copy of birth record"],
        [-2, 0, 6],
        strict=True,
    ):
        goal = Goal.objects.create(case=case, title="A safe place to sleep")
        Task.objects.create(case=case, goal=goal, title=title, due_on=today + timedelta(days=days))
        CaseNote.write(
            case, ines, "First conversation. Wants to start this week.", restricted=False
        )
    CaseNote.write(cases[1], ines, "Talked about their health. Keep between us.", restricted=True)
    Referral.objects.create(
        case=cases[1], partner=Partner.objects.all()[0], reason="A check of an old injury"
    )
    lose_contact(cases[4], ines)
    long_ago = now - timedelta(days=95)
    Case.objects.filter(pk=cases[4].pk).update(on_hold_since=long_ago, opened_at=long_ago)
    close(cases[5], OutcomeType.objects.get(name="Moved to permanent housing"), ines)

    # The same person, registered twice with the day and the month in another order.
    _person(ines, city.program, "Martha Quill", date(1979, 3, 8), "")
    _person(ines, city.program, "Marta Quill", date(1979, 8, 3), "")
    find_duplicates()

    SavedReport.objects.create(
        name="Encounters by area, this quarter",
        owner=paul,
        shared_with=OfficeRole.EXECUTIVE,
        definition={"kind": "encounters", "group_1": "area", "period": "this_quarter"},
    )
    stage(OLD_SHEET.encode(), "outreach-2025.csv", city.program, paul)
