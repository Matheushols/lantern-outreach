"""Receives the records of the phones. Each one gets its own answer."""

import hashlib
import json
from collections.abc import Mapping
from datetime import datetime, timedelta

from django.contrib.auth.decorators import login_not_required
from django.db import IntegrityError
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_POST

from lantern.organization.models import User
from lantern.outreach.content import EncounterData, InvalidContent
from lantern.outreach.models import Encounter, RejectedRecord
from lantern.outreach.phones import asking_phone
from lantern.outreach.sealing import CannotOpen, open_sealed

NO_CORRECTION = timedelta()
CLOCK_TOLERANCE = timedelta(minutes=5)
MOST_RECORDS = 100
MOST_CHARACTERS = 20_000
ENVELOPE = ("id", "iv", "content", "wrappedKey")


def clock_correction(sent_at: datetime) -> timedelta:
    """How wrong the clock of the phone is. Small differences are left alone."""
    difference = timezone.now() - sent_at
    return difference if abs(difference) > CLOCK_TOLERANCE else NO_CORRECTION


def store(data: EncounterData, author: User, correction: timedelta = NO_CORRECTION) -> Encounter:
    """Saves an encounter once, however many times the phone sends it (R03)."""
    if data.recorded_by_id != author.pk:
        raise InvalidContent("Recorded by another person")

    stored = Encounter.objects.filter(pk=data.id).first()
    if not stored:
        data.check_references()
        try:
            stored = data.save(correction)
        except IntegrityError:
            # The same record arrived twice at the same moment, and the other one was faster.
            stored = Encounter.objects.get(pk=data.id)
    if stored.content_hash != data.content_hash or stored.recorded_by_id != author.pk:
        raise InvalidContent("Same identifier, different content")
    return stored


def receive(envelope: Mapping[str, object], author: User, correction: timedelta) -> str:
    try:
        store(EncounterData.read(open_sealed(envelope)), author, correction)
    except CannotOpen:
        return _reject(envelope, author, correction, "The record could not be opened")
    except InvalidContent as problem:
        return _reject(envelope, author, correction, str(problem))
    return "saved"


def _reject(
    envelope: Mapping[str, object], author: User, correction: timedelta, reason: str
) -> str:
    kept = {
        part: str(envelope.get(part, "")).replace("\0", "")[:MOST_CHARACTERS] for part in ENVELOPE
    }
    digest = hashlib.sha256(json.dumps(kept).encode()).hexdigest()
    RejectedRecord.objects.get_or_create(
        author=author,
        envelope_hash=digest,
        defaults={
            "record_id": kept["id"][:36],
            "envelope": kept,
            "reason": reason,
            "clock_correction": correction,
        },
    )
    return "rejected"


@login_not_required
@require_POST
def sync(request: HttpRequest) -> HttpResponse:
    user = request.user
    if not isinstance(user, User):
        return JsonResponse({"error": "signed out"}, status=401)
    phone = asking_phone(request)
    if not phone or phone.blocked_at:
        return JsonResponse({"error": "blocked" if phone else "unknown phone"}, status=403)
    try:
        body = json.loads(request.body)
        records = body["records"]
        correction = clock_correction(datetime.fromisoformat(body["sentAt"]))
        envelopes = {str(envelope["id"]): envelope for envelope in records}
    except (ValueError, KeyError, TypeError, OverflowError):
        return JsonResponse({"error": "malformed request"}, status=400)
    if len(records) > MOST_RECORDS:
        return JsonResponse({"error": "too many records"}, status=413)

    results = [
        {"id": key, "status": receive(envelope, user, correction)}
        for key, envelope in envelopes.items()
    ]
    phone.last_sync_at = timezone.now()
    phone.save(update_fields=["last_sync_at"])
    return JsonResponse({"results": results})
