import pytest
from django.db import IntegrityError

from lantern.casework.models import Case, CaseNote
from lantern.organization.models import AuditEntry, Program, Role, User
from tests.conftest import Browser, StaffFactory


def test_writes_a_note(signed_in: Browser, case_manager: User, case: Case) -> None:
    browser = signed_in(case_manager)
    browser.post(f"/cases/{case.pk}/notes/", {"body": "Prefers <b>mornings</b>"})
    note = CaseNote.objects.get()
    assert note.author == case_manager
    assert "Prefers &lt;b&gt;mornings" in browser.get(f"/cases/{case.pk}/").text


def test_a_stranger_does_not_write(
    signed_in: Browser, staff: StaffFactory, case: Case, other_program: Program
) -> None:
    stranger = signed_in(staff(Role.CASE_MANAGER, other_program))
    assert stranger.post(f"/cases/{case.pk}/notes/", {"body": "x"}).status_code == 404
    assert not CaseNote.objects.exists()


@pytest.fixture
def secret(case: Case, case_manager: User) -> CaseNote:
    return CaseNote.write(case, case_manager, "Fears her brother", restricted=True)


def test_a_restricted_note_is_unreadable_in_the_database(secret: CaseNote) -> None:
    assert "brother" not in CaseNote.objects.values_list("body", flat=True).get()
    assert secret.text == "Fears her brother"
    with pytest.raises(IntegrityError):
        CaseNote.objects.create(
            case=secret.case, author=secret.author, body="plain", restricted=True
        )


def test_the_assigned_and_the_program_manager_read_it(
    signed_in: Browser, case_manager: User, manager: User, secret: CaseNote
) -> None:
    for reader in (case_manager, manager):
        page = signed_in(reader).get(f"/notes/{secret.pk}/")
        assert "Fears her brother" in page.text
        assert AuditEntry.objects.filter(
            user_id=reader.pk, action="opened", object_type="casenote"
        ).exists()


def test_a03_a_colleague_is_refused_and_the_attempt_recorded(
    signed_in: Browser, staff: StaffFactory, secret: CaseNote
) -> None:
    colleague = staff(Role.CASE_MANAGER)
    browser = signed_in(colleague)
    page = browser.get(f"/cases/{secret.case_id}/")
    assert "Restricted note" in page.text
    assert "brother" not in page.text
    assert browser.get(f"/notes/{secret.pk}/").status_code == 403
    assert AuditEntry.objects.filter(user_id=colleague.pk, action="was refused").count() == 1
