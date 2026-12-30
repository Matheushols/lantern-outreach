import pytest

from lantern.organization.models import AuditEntry, Program, Role, User
from lantern.outreach.models import Encounter, RejectedRecord
from tests.conftest import Browser, ContentFactory, StaffFactory, seal
from tests.test_sync import send


@pytest.fixture
def conflict(signed_in: Browser, worker: User, content: ContentFactory) -> RejectedRecord:
    """Two different records with the same identifier. The second is waiting for review."""
    original = content(note="original")
    send(signed_in(worker), seal(original), seal(original))
    send(signed_in(worker), seal({**original, "note": "other"}))
    return RejectedRecord.objects.get()


def test_a_supervisor_reads_and_saves_it_apart(
    signed_in: Browser, manager: User, conflict: RejectedRecord
) -> None:
    browser = signed_in(manager)
    page = f"/records-to-review/{conflict.pk}/"
    assert "other" in browser.get(page).text
    assert AuditEntry.objects.filter(action="opened", object_type="rejectedrecord").exists()

    assert "Not saved" in browser.post(page, {"settlement": "saved"}, follow=True).text
    browser.post(page, {"settlement": "separate"})
    assert set(Encounter.objects.values_list("note", flat=True)) == {"original", "other"}
    conflict.refresh_from_db()
    assert (conflict.settlement, conflict.settled_by, conflict.envelope) == (
        "separate",
        manager,
        {},
    )
    assert browser.get(page).status_code == 404, "it is settled only once"


def test_a_discarded_record_is_not_saved_when_it_arrives_again(
    signed_in: Browser, manager: User, worker: User, content: ContentFactory
) -> None:
    record = seal(content(area=999_999))
    send(signed_in(worker), record)
    kept = RejectedRecord.objects.get()
    signed_in(manager).post(f"/records-to-review/{kept.pk}/", {"settlement": "discarded"})
    assert send(signed_in(worker), record) == {record["id"]: "rejected"}
    assert RejectedRecord.objects.count() == 1
    assert not Encounter.objects.exists()


def test_only_supervisors_of_the_author(
    signed_in: Browser,
    conflict: RejectedRecord,
    worker: User,
    case_manager: User,
    staff: StaffFactory,
    other_program: Program,
) -> None:
    page = f"/records-to-review/{conflict.pk}/"
    assert signed_in(worker).get(page).status_code == 403
    assert signed_in(case_manager).get(page).status_code == 403
    assert signed_in(staff(Role.PROGRAM_MANAGER, other_program)).get(page).status_code == 404
