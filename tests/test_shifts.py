from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from lantern.organization.models import Program, Role, Shift, User
from tests.conftest import Browser, StaffFactory

HERE = ZoneInfo("America/Chicago")


def test_the_day_of_a_shift_is_the_local_day_it_started(worker: User, program: Program) -> None:
    late = Shift.start(program, worker, datetime(2027, 1, 19, 22, 0, tzinfo=HERE))
    after_midnight = Shift.start(program, worker, datetime(2027, 1, 20, 0, 30, tzinfo=HERE))
    assert late.service_date == date(2027, 1, 19)
    assert after_midnight.service_date == date(2027, 1, 20)


def test_starts_joins_and_ends_a_shift(
    signed_in: Browser, worker: User, staff: StaffFactory, program: Program
) -> None:
    theo = staff(Role.OUTREACH_WORKER)
    now = timezone.localtime().strftime("%Y-%m-%dT%H:%M")
    signed_in(worker).post("/shifts/", {"program": program.pk, "starts_at": now})
    shift = Shift.objects.get()
    signed_in(theo).post(f"/shifts/{shift.pk}/join/")
    assert set(shift.workers.all()) == {worker, theo}
    signed_in(theo).post(f"/shifts/{shift.pk}/end/")
    assert not Shift.objects.open().exists()


def test_refuses_a_start_far_from_now(signed_in: Browser, worker: User, program: Program) -> None:
    signed_in(worker).post("/shifts/", {"program": program.pk, "starts_at": "2020-01-01T22:00"})
    assert not Shift.objects.exists()


def test_other_programs_are_out_of_reach(
    signed_in: Browser, worker: User, staff: StaffFactory, other_program: Program
) -> None:
    now = timezone.now() - timedelta(hours=1)
    stranger = staff(Role.OUTREACH_WORKER, other_program)
    shift = Shift.start(other_program, stranger, now)
    browser = signed_in(worker)
    assert "Family Shelter" not in browser.get("/shifts/").text
    assert browser.post(f"/shifts/{shift.pk}/join/").status_code == 404
    assert browser.post(f"/shifts/{shift.pk}/end/").status_code == 404
    data = {"program": other_program.pk, "starts_at": timezone.localtime().isoformat()[:16]}
    browser.post("/shifts/", data)
    assert Shift.objects.count() == 1


def test_who_sees_past_shifts(
    worker: User, manager: User, case_manager: User, staff: StaffFactory, program: Program
) -> None:
    Shift.start(program, worker, timezone.now())
    seen_by = {
        person: Shift.objects.visible_to(person).count()
        for person in [worker, manager, case_manager, staff(Role.OUTREACH_WORKER)]
    }
    assert list(seen_by.values()) == [1, 1, 1, 0]
