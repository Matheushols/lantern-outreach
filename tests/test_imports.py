import pytest

from lantern.clients.duplicates import find_duplicates, merge
from lantern.clients.models import Client, ClientStatus, EncounterLink, managed_clients
from lantern.clients.profiles import consent_again
from lantern.migration.loading import NotLoaded, load, sign_off, undo
from lantern.migration.models import ImportBatch, StagingRow
from lantern.migration.planning import planned, preview
from lantern.organization.models import Area, Program, ServiceType, Shift, User
from lantern.outreach.models import Encounter
from tests.conftest import Browser, EncounterFactory, PersonFactory
from tests.test_checking import checked

ROWS = """\
01/02/2025,Old Rail Yard,Socks,2,Walter Finch,05/04/1961,
01/02/2025,Old Rail Yard,Socks,2,Walter Finch,05/04/1961,
01/03/2025,Old Rail Yard,Food,,walter finch,05/04/1961,
02/03/2025,Old Rail Yard,,,,,Anonymous
02/30/2025,Old Rail Yard,,,,,Impossible
"""


@pytest.fixture(autouse=True)
def lists(area: Area, socks: ServiceType, food: ServiceType) -> None:
    pass


def test_the_preview_counts_and_saves_nothing(
    signed_in: Browser, program: Program, manager: User
) -> None:
    batch = checked(ROWS, program, manager)
    shown = preview(batch)
    assert (shown.read, shown.problems, shown.encounters, shown.people) == (5, 1, 4, 1)
    assert shown.months == [("2025-01", 3, 5), ("2025-02", 1, 0)]
    assert "Nothing was saved yet" in signed_in(manager).get(f"/imports/{batch.pk}/").text
    assert not Encounter.objects.exists()


def test_identifiers_depend_on_the_content(program: Program, manager: User) -> None:
    first = {item.id for item in planned(checked(ROWS, program, manager))}
    turned = "".join(reversed(ROWS.splitlines(keepends=True)))
    assert {item.id for item in planned(checked(turned, program, manager))} == first
    assert len(first) == 4, "two equal rows are two encounters"


def loaded(text: str, program: Program, manager: User) -> ImportBatch:
    batch = checked(text, program, manager)
    load(batch, len(text.splitlines()), manager, leave_out_problems=True)
    batch.refresh_from_db()
    return batch


def test_loads_encounters_and_restricted_profiles(program: Program, manager: User) -> None:
    batch = loaded(ROWS, program, manager)
    assert batch.encounters.count() == Encounter.objects.count() == 4
    walter = Client.objects.get()
    assert (walter.status, walter.links.count()) == (ClientStatus.RESTRICTED, 3)
    assert not managed_clients(manager).exists(), "without consent it is out of daily use"
    assert list(Client.objects.without_consent(manager)) == [walter]
    dates = Encounter.objects.values_list("shift__service_date", flat=True).distinct()
    assert dates.count() == 3


def test_m01_the_same_file_twice_changes_nothing(program: Program, manager: User) -> None:
    loaded(ROWS, program, manager)
    before = (Encounter.objects.count(), Client.objects.count(), EncounterLink.objects.count())
    assert loaded(ROWS, program, manager).encounters.count() == 0
    after = (Encounter.objects.count(), Client.objects.count(), EncounterLink.objects.count())
    assert after == before


def test_a_corrected_file_adds_only_the_corrected_row(program: Program, manager: User) -> None:
    loaded(ROWS, program, manager)
    corrected = loaded(ROWS.replace("02/30/2025", "02/28/2025"), program, manager)
    assert corrected.encounters.count() == 1
    assert Encounter.objects.count() == 5


def test_the_manager_signs_on_numbers(program: Program, manager: User) -> None:
    batch = checked(ROWS, program, manager)
    with pytest.raises(NotLoaded, match="5 were read"):
        load(batch, 4, manager, leave_out_problems=True)
    with pytest.raises(NotLoaded, match="rows with problems"):
        load(batch, 5, manager)
    with pytest.raises(NotLoaded):
        sign_off(batch, manager)
    load(batch, 5, manager, leave_out_problems=True)
    with pytest.raises(NotLoaded):
        load(batch, 5, manager, leave_out_problems=True)


def test_signing_off_deletes_the_staging_area(
    signed_in: Browser, program: Program, manager: User
) -> None:
    batch = loaded(ROWS, program, manager)
    signed_in(manager).post(f"/imports/{batch.pk}/sign/")
    assert not StagingRow.objects.exists()
    assert Encounter.objects.count() == 4
    assert "signed off" in signed_in(manager).get(f"/imports/{batch.pk}/").text.lower()


def test_an_existing_profile_is_suggested_and_never_reused(
    program: Program, manager: User, person: PersonFactory
) -> None:
    walter = person("Walter Finch")
    loaded(ROWS, program, manager)
    imported = Client.objects.get(status=ClientStatus.RESTRICTED)
    assert find_duplicates() == 1
    merge(imported, walter, manager)
    assert loaded(ROWS, program, manager).clients.count() == 0


def test_m02_undoing_removes_only_its_records(
    signed_in: Browser,
    program: Program,
    manager: User,
    encounter: EncounterFactory,
    person: PersonFactory,
) -> None:
    street, walter = encounter(), person("Walter Finch")
    first = loaded(ROWS, program, manager)
    second = loaded("03/03/2025,Old Rail Yard,,,Walter Finch,05/04/1961,\n", program, manager)
    signed_in(manager).post(f"/imports/{first.pk}/undo/")
    first.refresh_from_db()
    assert first.status == ImportBatch.Status.UNDONE
    left = set(Encounter.objects.values_list("pk", flat=True))
    assert left == {street.pk, second.encounters.get().encounter_id}
    assert Client.objects.count() == 2, "the second file still uses the imported profile"
    assert Client.objects.filter(pk=walter.pk).exists()
    assert Shift.objects.count() == 2

    assert loaded(ROWS, program, manager).encounters.count() == 4, "it can be loaded again"


def test_an_import_with_work_on_it_is_not_undone(program: Program, manager: User) -> None:
    batch = loaded(ROWS, program, manager)
    consent_again(Client.objects.get(), ["profile"], "signed", manager)
    with pytest.raises(NotLoaded, match="already worked"):
        undo(batch, manager)
    assert Encounter.objects.count() == 4


def test_a_signed_import_is_not_undone(program: Program, manager: User) -> None:
    batch = loaded(ROWS, program, manager)
    sign_off(batch, manager)
    with pytest.raises(NotLoaded):
        undo(batch, manager)
