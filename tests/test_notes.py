from lantern.casework.models import Case, CaseNote
from lantern.organization.models import Program, Role, User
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
