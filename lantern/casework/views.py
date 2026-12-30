from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from lantern.casework.forms import AssignForm, NoteForm
from lantern.casework.life_cycle import NotPossible, assign, open_case
from lantern.casework.models import Case, CaseStatus
from lantern.clients.models import managed_clients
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
        note = form.save(commit=False)
        note.case, note.author = case, request.user
        note.save()
        AuditEntry.record(request.user, "wrote", note)
    return redirect("case", pk)
