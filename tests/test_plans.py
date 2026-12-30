from datetime import timedelta

from django.utils import timezone

from lantern.casework.life_cycle import lose_contact
from lantern.casework.models import Case, Goal, Referral, Task
from lantern.clients.links import link
from lantern.clients.models import LinkOrigin
from lantern.organization.models import Partner, Program, Role, User
from tests.conftest import Browser, EncounterFactory, StaffFactory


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


def test_follows_a_referral(signed_in: Browser, case_manager: User, case: Case) -> None:
    clinic = Partner.objects.create(name="Lakeport Clinic")
    closed = Partner.objects.create(name="Old Clinic", is_active=False)
    browser = signed_in(case_manager)
    for partner in (clinic, closed):
        data = {"referral-partner": partner.pk, "referral-reason": "Feet"}
        browser.post(f"/cases/{case.pk}/refer/", data)
    referral = Referral.objects.get()
    assert (referral.partner, referral.status) == (clinic, Referral.Status.SENT)
    browser.post(f"/referrals/{referral.pk}/", {"status": "completed"})
    browser.post(f"/referrals/{referral.pk}/", {"status": "nonsense"})
    referral.refresh_from_db()
    assert referral.status == Referral.Status.COMPLETED


def test_my_day_has_what_needs_attention(
    signed_in: Browser,
    staff: StaffFactory,
    case_manager: User,
    case: Case,
    encounter: EncounterFactory,
) -> None:
    today = timezone.localdate()
    for title, days in [("Late", -2), ("Today", 0), ("Soon", 3), ("Far", 30)]:
        Task.objects.create(case=case, title=title, due_on=today + timedelta(days=days))
    link(encounter(followUp=True), case.client, LinkOrigin.RECORDED, case_manager)
    lose_contact(case, case_manager)

    page = signed_in(case_manager).get("/my-day/").context
    assert [task.title for task in page["due"]] == ["Late", "Today"]
    assert [task.title for task in page["coming"]] == ["Soon"]
    assert list(page["lost"]) == [case]
    assert page["asked"].count() == 1

    colleague = signed_in(staff(Role.CASE_MANAGER)).get("/my-day/").context
    assert not any(colleague[name] for name in ("due", "coming", "lost", "asked"))
