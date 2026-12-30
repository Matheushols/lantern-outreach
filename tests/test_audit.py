import pytest
from django.db import Error, transaction

from lantern.organization.models import AuditEntry, Program, Role, User
from tests.conftest import Browser, StaffFactory


def test_the_database_refuses_to_change_the_log(worker: User) -> None:
    AuditEntry.record(worker, "opened", worker)
    for change in [
        lambda: AuditEntry.objects.update(action="nothing"),
        lambda: AuditEntry.objects.all().delete(),
    ]:
        with pytest.raises(Error, match="cannot be changed"), transaction.atomic():
            change()


def test_changes_by_administrators_are_recorded(
    signed_in: Browser, administrator: User, worker: User, manager: User
) -> None:
    signed_in(administrator).post(f"/administration/users/{worker.pk}/reset-password/")
    entry = AuditEntry.objects.get()
    assert (entry.user_id, entry.object_type, entry.object_id) == (
        administrator.pk,
        "user",
        str(worker.pk),
    )
    assert "gave a temporary password" in signed_in(manager).get("/access-log/").text


def test_managers_read_the_log_of_their_programs(
    signed_in: Browser, manager: User, worker: User, staff: StaffFactory, other_program: Program
) -> None:
    stranger = staff(Role.OUTREACH_WORKER, other_program, name="Someone Else")
    AuditEntry.record(worker, "opened", worker)
    AuditEntry.record(stranger, "opened", stranger)
    text = signed_in(manager).get("/access-log/").text
    assert "Rosa Lind" in text
    assert "Someone Else" not in text
    assert signed_in(worker).get("/access-log/").status_code == 403
