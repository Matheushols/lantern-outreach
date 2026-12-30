from datetime import timedelta

from django.utils import timezone

from lantern.casework.models import Case, Goal, Task
from lantern.organization.models import Program, Role, User
from tests.conftest import Browser, StaffFactory


def test_plans_a_goal_and_its_task(signed_in: Browser, case_manager: User, case: Case) -> None:
    browser = signed_in(case_manager)
    page = f"/cases/{case.pk}/plan/"
    browser.post(page, {"goal-title": "A room of his own"})
    goal = Goal.objects.get()
    due = timezone.localdate() - timedelta(days=1)
    browser.post(
        page, {"task-title": "Get an ID", "task-due_on": due.isoformat(), "task-goal": goal.pk}
    )
    task = Task.objects.get()
    assert (task.case, task.goal, task.late) == (case, goal, True)

    part = browser.post(f"/tasks/{task.pk}/finish/", headers={"HX-Request": "1"})
    assert "done" in part.text
    task.refresh_from_db()
    assert task.done_at
    assert not task.late


def test_a_task_needs_a_date(signed_in: Browser, case_manager: User, case: Case) -> None:
    signed_in(case_manager).post(f"/cases/{case.pk}/plan/", {"task-title": "Someday"})
    assert not Task.objects.exists()


def test_a_stranger_does_not_touch_the_plan(
    signed_in: Browser, staff: StaffFactory, case: Case, other_program: Program
) -> None:
    task = Task.objects.create(case=case, title="Get an ID", due_on=timezone.localdate())
    goal = Goal.objects.create(case=case, title="A room")
    stranger = signed_in(staff(Role.CASE_MANAGER, other_program))
    for page in (f"/tasks/{task.pk}/finish/", f"/goals/{goal.pk}/reach/"):
        assert stranger.post(page).status_code == 404
