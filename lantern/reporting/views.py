from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from lantern.organization.access import StaffRequest, allow
from lantern.organization.models import AuditEntry, Role
from lantern.reporting.forms import MeasureForm, TargetForm
from lantern.reporting.models import ContractTarget, Measure
from lantern.reporting.progress import progress

only_program_managers = allow(Role.PROGRAM_MANAGER)
only_managers = allow(Role.CASE_MANAGER, Role.PROGRAM_MANAGER)


@only_managers
def targets(request: StaffRequest) -> HttpResponse:
    programs = request.user.programs(Role.CASE_MANAGER, Role.PROGRAM_MANAGER)
    found = ContractTarget.objects.filter(program__in=programs).select_related("program", "measure")
    context = {"rows": [progress(target) for target in found], "measures": Measure.objects.all()}
    return render(request, "reporting/targets.html", context)


@only_program_managers
def target_details(request: StaffRequest, pk: int | None = None) -> HttpResponse:
    managed = ContractTarget.objects.filter(program__in=request.user.programs(Role.PROGRAM_MANAGER))
    target = get_object_or_404(managed, pk=pk) if pk else None
    form = TargetForm(request.user, request.POST or None, instance=target)
    if request.method == "POST" and form.is_valid():
        AuditEntry.record(request.user, "changed" if pk else "created", form.save())
        messages.success(request, "Saved.")
        return redirect("targets")
    title = "Change target" if pk else "New target"
    return render(request, "organization/form.html", {"title": title, "form": form})


@only_program_managers
def new_measure(request: StaffRequest) -> HttpResponse:
    """Measures are not changed later: past targets were agreed with that definition."""
    form = MeasureForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        AuditEntry.record(request.user, "created", form.save())
        messages.success(request, "Saved.")
        return redirect("targets")
    return render(request, "organization/form.html", {"title": "New measure", "form": form})
