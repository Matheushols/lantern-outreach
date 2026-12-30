import uuid
from collections.abc import Callable
from itertools import count

import pytest
from django.test import Client
from django.utils import timezone

from lantern.organization.models import (
    Area,
    Membership,
    OfficeRole,
    Program,
    Role,
    ServiceType,
    Shift,
    User,
)
from lantern.outreach.content import EncounterData
from lantern.outreach.models import Encounter

PASSWORD = "a warm cup of tea"


@pytest.fixture(autouse=True)
def fast_passwords(settings: object) -> None:
    """Argon2 is slow on purpose. Only the tests about passwords need it."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def user(db: None) -> User:
    return User.objects.create_user("rosa", PASSWORD, display_name="Rosa Lind")


@pytest.fixture
def program(db: None) -> Program:
    return Program.objects.create(name="Night Outreach")


@pytest.fixture
def other_program(db: None) -> Program:
    return Program.objects.create(name="Family Shelter")


type StaffFactory = Callable[..., User]


@pytest.fixture
def staff(program: Program) -> StaffFactory:
    """Creates a person with a role, by default in the first program."""
    numbers = count(1)

    def create(role: str, where: Program = program, name: str = "") -> User:
        username = f"{role}{next(numbers)}"
        name = name or username
        if role in OfficeRole.values:
            return User.objects.create_user(username, display_name=name, office_role=role)
        person = User.objects.create_user(username, display_name=name)
        Membership.objects.create(user=person, program=where, role=role)
        return person

    return create


type Browser = Callable[[User], Client]


@pytest.fixture
def signed_in() -> Browser:
    """A browser that already passed the password and, for office roles, the code."""

    def sign_in(person: User) -> Client:
        browser = Client()
        browser.force_login(person)
        session = browser.session
        session["office"] = person.needs_second_factor
        session.save()
        return browser

    return sign_in


@pytest.fixture
def worker(staff: StaffFactory) -> User:
    return staff(Role.OUTREACH_WORKER, name="Rosa Lind")


@pytest.fixture
def case_manager(staff: StaffFactory) -> User:
    return staff(Role.CASE_MANAGER, name="Ines Moore")


@pytest.fixture
def manager(staff: StaffFactory) -> User:
    return staff(Role.PROGRAM_MANAGER, name="Paul Grant")


@pytest.fixture
def executive(staff: StaffFactory) -> User:
    return staff(OfficeRole.EXECUTIVE)


@pytest.fixture
def administrator(staff: StaffFactory) -> User:
    return staff(OfficeRole.ADMINISTRATOR)


@pytest.fixture
def area(db: None) -> Area:
    return Area.objects.create(name="Old Rail Yard")


@pytest.fixture
def socks(db: None) -> ServiceType:
    return ServiceType.objects.create(name="Socks", position=1)


@pytest.fixture
def food(db: None) -> ServiceType:
    return ServiceType.objects.create(name="Food", position=2)


@pytest.fixture
def shift(program: Program, worker: User) -> Shift:
    return Shift.start(program, worker, timezone.now())


type ContentFactory = Callable[..., dict[str, object]]


@pytest.fixture
def content(shift: Shift, area: Area, worker: User) -> ContentFactory:
    """Writes an encounter the way the phone does."""

    def write(**changes: object) -> dict[str, object]:
        return {
            "id": str(uuid.uuid4()),
            "shift": shift.pk,
            "area": area.pk,
            "recordedBy": worker.pk,
            "recordedAt": timezone.now().isoformat(),
            "services": [],
            "note": "",
            "clientHint": "",
            "followUp": False,
            "referral": None,
            **changes,
        }

    return write


type EncounterFactory = Callable[..., Encounter]


@pytest.fixture
def encounter(content: ContentFactory) -> EncounterFactory:
    return lambda **changes: EncounterData.read(content(**changes)).save()
