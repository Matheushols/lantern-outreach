"""Records that phones sent and the system could not accept. A supervisor decides (section 8.4)."""

from dataclasses import replace
from uuid import uuid5

from django.contrib import messages
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from lantern.organization.access import StaffRequest, allow
from lantern.organization.models import (
    Area,
    AuditEntry,
    Membership,
    Partner,
    Role,
    ServiceType,
    Shift,
    User,
)
from lantern.outreach.content import EncounterData, InvalidContent
from lantern.outreach.models import RejectedRecord
from lantern.outreach.sealing import CannotOpen, open_sealed
from lantern.outreach.sync import store

Settlement = RejectedRecord.Settlement


def people_supervised_by(user: User) -> set[int]:
    managed = user.programs(Role.PROGRAM_MANAGER)
    people = Membership.objects.filter(program__in=managed)
    return set(people.values_list("user_id", flat=True))


@allow(Role.PROGRAM_MANAGER)
def rejected_records(request: StaffRequest) -> HttpResponse:
    people = people_supervised_by(request.user)
    records = RejectedRecord.objects.filter(author__in=people).select_related("author")
    context = {"waiting": records.filter(settlement=""), "settled": records.exclude(settlement="")}
    return render(request, "outreach/rejected_records.html", context)


@allow(Role.PROGRAM_MANAGER)
@transaction.atomic
def rejected_record(request: StaffRequest, pk: int) -> HttpResponse:
    people = people_supervised_by(request.user)
    waiting = RejectedRecord.objects.select_for_update().filter(settlement="", author__in=people)
    record = get_object_or_404(waiting, pk=pk)
    data = _read(record)

    if request.method == "POST":
        settlement = request.POST.get("settlement")
        try:
            if settlement == Settlement.SAVED and data:
                store(data, record.author, record.clock_correction)
            elif settlement == Settlement.SEPARATE and data:
                other = uuid5(data.id, record.envelope_hash)
                store(replace(data, id=other), record.author, record.clock_correction)
            elif settlement != Settlement.DISCARDED:
                raise InvalidContent("The record could not be opened")
        except InvalidContent as problem:
            messages.error(request, f"Not saved: {problem}.")
            return redirect("rejected-record", pk)
        record.settlement = settlement
        record.settled_by = request.user
        record.settled_at = timezone.now()
        record.envelope = {}
        record.save()
        AuditEntry.record(request.user, f"settled as {settlement}", record)
        messages.success(request, "Settled.")
        return redirect("rejected-records")

    AuditEntry.record(request.user, "opened", record)
    context = {"record": record, "content": _describe(data) if data else None}
    return render(request, "outreach/rejected_record.html", context)


def _read(record: RejectedRecord) -> EncounterData | None:
    try:
        return EncounterData.read(open_sealed(record.envelope))
    except (CannotOpen, InvalidContent):
        return None


def _describe(data: EncounterData) -> dict[str, object]:
    """Shows what can be recognised, even when part of the content is not valid."""
    names = dict(ServiceType.objects.filter(pk__in=data.services).values_list("pk", "name"))
    services = [
        f"{names.get(service, 'Unknown service')} × {quantity}"
        for service, quantity in data.services.items()
    ]
    return {
        "Shift": Shift.objects.filter(pk=data.shift_id).first() or "Unknown",
        "Area": Area.objects.filter(pk=data.area_id).first() or "Unknown",
        "Time on the phone": timezone.localtime(data.recorded_at).strftime("%d %B %Y, %H:%M"),
        "Given": ", ".join(services) or "Nothing recorded",
        "Person": data.client_hint or "Anonymous",
        "Referral": Partner.objects.filter(pk=data.referred_to_id or 0).first() or "None",
        "Follow-up": "Needed" if data.needs_follow_up else "Not needed",
        "Note": data.note or "None",
    }
