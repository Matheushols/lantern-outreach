from uuid import UUID

from django.contrib import messages
from django.db.models import Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from lantern.organization.access import StaffRequest, allow
from lantern.organization.models import AuditEntry, Role, Shift
from lantern.outreach.forms import CorrectionForm
from lantern.outreach.models import Encounter, ServiceGiven

only_program_staff = allow(*Role.values)


@only_program_staff
def shift_details(request: StaffRequest, pk: int) -> HttpResponse:
    shifts = Shift.objects.visible_to(request.user).select_related("program")
    shift = get_object_or_404(shifts, pk=pk)
    encounters = shift.encounters.select_related("area", "recorded_by")
    given = ServiceGiven.objects.filter(encounter__shift=shift)
    context = {
        "shift": shift,
        "encounters": encounters.prefetch_related("services__type"),
        "totals": given.values("type__name").annotate(units=Sum("quantity")).order_by("-units"),
    }
    return render(request, "outreach/shift.html", context)


@only_program_staff
def encounter_details(request: StaffRequest, pk: UUID) -> HttpResponse:
    encounters = Encounter.objects.visible_to(request.user)
    encounter = get_object_or_404(encounters.select_related("shift__program", "area"), pk=pk)
    context = {
        "encounter": encounter,
        "revisions": encounter.revisions.select_related("author"),
    }
    return render(request, "outreach/encounter.html", context)


@only_program_staff
def correct_encounter(request: StaffRequest, pk: UUID) -> HttpResponse:
    encounter = get_object_or_404(Encounter.objects.visible_to(request.user), pk=pk)
    form = CorrectionForm(request.POST or None, instance=encounter)
    if request.method == "POST" and form.is_valid():
        form.correct(request.user)
        AuditEntry.record(request.user, "corrected", encounter)
        messages.success(request, "Corrected. The previous content is kept below.")
        return redirect("encounter", pk)
    context = {"title": "Correct an encounter", "form": form, "action": "Save correction"}
    return render(request, "organization/form.html", context)
