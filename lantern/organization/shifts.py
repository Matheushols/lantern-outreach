from django.contrib import messages
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from lantern.organization.access import StaffRequest, allow
from lantern.organization.forms import ShiftForm
from lantern.organization.models import AuditEntry, Role, Shift

only_program_staff = allow(*Role.values)


@only_program_staff
def shifts(request: StaffRequest) -> HttpResponse:
    form = ShiftForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        shift = Shift.start(data["program"], request.user, data["starts_at"])
        AuditEntry.record(request.user, "started", shift)
        messages.success(request, "The shift is open.")
        return redirect("shifts")

    known = Shift.objects.select_related("program").prefetch_related("workers")
    context = {
        "form": form,
        "open_shifts": known.open().filter(program__in=request.user.programs()),
        "past_shifts": known.visible_to(request.user).filter(ended_at__isnull=False)[:30],
    }
    return render(request, "organization/shifts.html", context)


@only_program_staff
@require_POST
def join_shift(request: StaffRequest, pk: int) -> HttpResponse:
    shift = get_object_or_404(Shift.objects.open(), pk=pk, program__in=request.user.programs())
    shift.workers.add(request.user)
    AuditEntry.record(request.user, "joined", shift)
    return redirect("shifts")


@only_program_staff
@require_POST
def end_shift(request: StaffRequest, pk: int) -> HttpResponse:
    """Phones may still send encounters of a shift that ended."""
    managed = request.user.programs(Role.PROGRAM_MANAGER)
    shift = get_object_or_404(
        Shift.objects.open().filter(
            Q(program__in=managed)
            | Q(pk__in=request.user.shifts.values("pk"), program__in=request.user.programs())
        ),
        pk=pk,
    )
    shift.ended_at = max(timezone.now(), shift.starts_at)
    shift.save(update_fields=["ended_at"])
    AuditEntry.record(request.user, "ended", shift)
    messages.success(request, "The shift ended. Check that every phone has sent its records.")
    return redirect("shifts")
