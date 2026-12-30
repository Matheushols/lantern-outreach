from datetime import timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from lantern.casework.forms import (
    AssignForm,
    CloseForm,
    GoalForm,
    NoteForm,
    ReferralForm,
    ReferralStatusForm,
    TaskForm,
)
from lantern.casework.life_cycle import NotPossible, assign, close, lose_contact, open_case, resume
from lantern.casework.models import Case, CaseNote, CaseStatus, Goal, Referral, Task
from lantern.clients.models import EncounterLink, managed_clients
from lantern.organization.access import StaffRequest, allow
from lantern.organization.models import AuditEntry, Role

only_managers = allow(Role.CASE_MANAGER, Role.PROGRAM_MANAGER)


@only_managers
def cases(request: StaffRequest) -> HttpResponse:
    visible = Case.objects.visible_to(request.user)
    current = visible.exclude(status=CaseStatus.CLOSED)
    related = ("client__merged_into", "program", "manager")
    context = {
        "own": current.filter(manager=request.user).select_related(*related),
        "others": current.exclude(manager=request.user).select_related(*related),
    }
    return render(request, "casework/cases.html", context)


@only_managers
def cases_of_client(request: StaffRequest, pk: int) -> HttpResponse:
    """A part of the profile page, which belongs to another module."""
    client = get_object_or_404(managed_clients(request.user), pk=pk)
    managed = request.user.programs(Role.CASE_MANAGER, Role.PROGRAM_MANAGER)
    if request.method == "POST":
        program = get_object_or_404(managed, pk=request.POST.get("program"))
        try:
            return redirect("case", open_case(client, program, request.user).pk)
        except NotPossible as problem:
            messages.error(request, str(problem))
            return redirect("client", pk)
    found = Case.objects.visible_to(request.user).filter(client__in=client.family())
    context = {
        "client": client,
        "cases": found.select_related("program", "manager"),
        "programs": managed.exclude(pk__in=found.exclude(status="closed").values("program")),
    }
    return render(request, "casework/cases_of_client.html", context)


@only_managers
def case_details(request: StaffRequest, pk: int) -> HttpResponse:
    case = get_object_or_404(Case.objects.visible_to(request.user), pk=pk)
    AuditEntry.record(request.user, "opened", case)
    context = {
        "case": case,
        "assign_form": AssignForm(case),
        "note_form": NoteForm(),
        "close_form": CloseForm(),
        "referrals": case.referrals.select_related("partner"),
        "referral_form": ReferralForm(),
        "referral_states": Referral.Status.choices,
        "goals": case.goals.all(),
        "goal_form": GoalForm(),
        "tasks": case.tasks.select_related("goal"),
        "task_form": TaskForm(case),
        "notes": case.notes.select_related("author"),
    }
    return render(request, "casework/case.html", context)


@only_managers
@require_POST
def assign_case(request: StaffRequest, pk: int) -> HttpResponse:
    case = get_object_or_404(Case.objects.visible_to(request.user), pk=pk)
    form = AssignForm(case, request.POST)
    if form.is_valid():
        try:
            assign(case, form.cleaned_data["manager"], request.user)
            messages.success(request, "Assigned.")
        except NotPossible as problem:
            messages.error(request, str(problem))
    return redirect("case", pk)


@only_managers
@require_POST
def write_note(request: StaffRequest, pk: int) -> HttpResponse:
    case = get_object_or_404(Case.objects.visible_to(request.user), pk=pk)
    form = NoteForm(request.POST)
    if form.is_valid():
        data = form.cleaned_data
        note = CaseNote.write(case, request.user, data["body"], restricted=data["restricted"])
        AuditEntry.record(request.user, "wrote", note)
    return redirect("case", pk)


@only_managers
def restricted_note(request: StaffRequest, pk: int) -> HttpResponse:
    """Every attempt leaves a trace, whether or not the note was shown (R14)."""
    visible = CaseNote.objects.filter(case__in=Case.objects.visible_to(request.user))
    note = get_object_or_404(visible.select_related("case", "author"), pk=pk, restricted=True)
    if not note.can_be_read_by(request.user):
        AuditEntry.record(request.user, "was refused", note)
        raise PermissionDenied
    AuditEntry.record(request.user, "opened", note)
    return render(request, "casework/restricted_note.html", {"note": note})


@only_managers
@require_POST
def plan(request: StaffRequest, pk: int) -> HttpResponse:
    """Adds a goal or a task to the plan."""
    case = get_object_or_404(Case.objects.visible_to(request.user), pk=pk)
    adding_task = "task-title" in request.POST
    form = TaskForm(case, request.POST) if adding_task else GoalForm(request.POST)
    form.instance.case = case
    if form.is_valid():
        AuditEntry.record(request.user, "planned", form.save())
    else:
        messages.error(request, "Not added. A task needs a title and a date, a goal needs a title.")
    return redirect("case", pk)


@only_managers
@require_POST
def finish_task(request: StaffRequest, pk: int) -> HttpResponse:
    """Marks a task as done, or as not done when it was marked by mistake."""
    visible = Case.objects.visible_to(request.user)
    task = get_object_or_404(Task, pk=pk, case__in=visible)
    task.done_at = None if task.done_at else timezone.now()
    task.save(update_fields=["done_at"])
    AuditEntry.record(request.user, "finished" if task.done_at else "took back", task)
    if "HX-Request" in request.headers:
        return render(request, "casework/task.html", {"task": task})
    return redirect("case", task.case_id)


@only_managers
@require_POST
def reach_goal(request: StaffRequest, pk: int) -> HttpResponse:
    visible = Case.objects.visible_to(request.user)
    goal = get_object_or_404(Goal, pk=pk, case__in=visible)
    goal.reached_at = None if goal.reached_at else timezone.now()
    goal.save(update_fields=["reached_at"])
    AuditEntry.record(request.user, "reached" if goal.reached_at else "took back", goal)
    return redirect("case", goal.case_id)


@only_managers
@require_POST
def refer(request: StaffRequest, pk: int) -> HttpResponse:
    case = get_object_or_404(Case.objects.visible_to(request.user), pk=pk)
    form = ReferralForm(request.POST, instance=Referral(case=case))
    if form.is_valid():
        AuditEntry.record(request.user, "sent", form.save())
    else:
        messages.error(request, "Not sent. Choose the organisation and write the reason.")
    return redirect("case", pk)


@only_managers
@require_POST
def update_referral(request: StaffRequest, pk: int) -> HttpResponse:
    visible = Case.objects.visible_to(request.user)
    referral = get_object_or_404(Referral, pk=pk, case__in=visible)
    form = ReferralStatusForm(request.POST, instance=referral)
    if form.is_valid():
        AuditEntry.record(request.user, f"marked as {referral.status}", form.save())
    return redirect("case", referral.case_id)


@only_managers
@require_POST
def change_state(request: StaffRequest, pk: int) -> HttpResponse:
    case = get_object_or_404(Case.objects.visible_to(request.user), pk=pk)
    form = CloseForm(request.POST)
    try:
        match request.POST.get("step"):
            case "lose-contact":
                lose_contact(case, request.user)
            case "resume":
                resume(case, request.user)
            case "close" if form.is_valid():
                close(case, form.cleaned_data["outcome"], request.user)
            case _:
                raise NotPossible("Choose the outcome.")
    except NotPossible as problem:
        messages.error(request, str(problem))
    return redirect("case", pk)


@allow(Role.CASE_MANAGER)
def my_day(request: StaffRequest) -> HttpResponse:
    today = timezone.localdate()
    own = Case.objects.visible_to(request.user).filter(manager=request.user)
    current = own.exclude(status=CaseStatus.CLOSED)
    tasks = Task.objects.filter(case__in=current, done_at=None)
    tasks = tasks.select_related("goal", "case__client__merged_into")
    # Workers may ask for a follow-up in the street, about someone who is known.
    asked = EncounterLink.objects.filter(
        Q(client__cases__in=current) | Q(client__merged_into__cases__in=current),
        undone_at=None,
        encounter__needs_follow_up=True,
        encounter__recorded_at__gte=timezone.now() - timedelta(days=14),
    ).select_related("client__merged_into", "encounter__area")
    context = {
        "today": today,
        "due": tasks.filter(due_on__lte=today),
        "coming": tasks.filter(due_on__gt=today, due_on__lte=today + timedelta(days=7)),
        "lost": current.filter(status=CaseStatus.ON_HOLD).select_related("client__merged_into"),
        "asked": asked.distinct(),
    }
    return render(request, "casework/my_day.html", context)
