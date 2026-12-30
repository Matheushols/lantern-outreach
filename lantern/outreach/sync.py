"""Receives the records of the phones. Each one gets its own answer."""

import hashlib
import json
from collections.abc import Mapping

from django.contrib.auth.decorators import login_not_required
from django.db import IntegrityError
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.http import require_POST

from lantern.organization.models import User
from lantern.outreach.content import EncounterData, InvalidContent
from lantern.outreach.models import Encounter, RejectedRecord
from lantern.outreach.sealing import CannotOpen, open_sealed

MOST_RECORDS = 100
MOST_CHARACTERS = 20_000
ENVELOPE = ("id", "iv", "content", "wrappedKey")


def store(data: EncounterData, author: User) -> Encounter:
    """Saves an encounter once, however many times the phone sends it (R03)."""
    if data.recorded_by_id != author.pk:
        raise InvalidContent("Recorded by another person")

    stored = Encounter.objects.filter(pk=data.id).first()
    if not stored:
        data.check_references()
        try:
            stored = data.save()
        except IntegrityError:
            # The same record arrived twice at the same moment, and the other one was faster.
            stored = Encounter.objects.get(pk=data.id)
    if stored.content_hash != data.content_hash or stored.recorded_by_id != author.pk:
        raise InvalidContent("Same identifier, different content")
    return stored


def receive(envelope: Mapping[str, object], author: User) -> str:
    try:
        store(EncounterData.read(open_sealed(envelope)), author)
    except CannotOpen:
        return _reject(envelope, author, "The record could not be opened")
    except InvalidContent as problem:
        return _reject(envelope, author, str(problem))
    return "saved"


def _reject(envelope: Mapping[str, object], author: User, reason: str) -> str:
    kept = {part: str(envelope.get(part, ""))[:MOST_CHARACTERS] for part in ENVELOPE}
    digest = hashlib.sha256(json.dumps(kept).encode()).hexdigest()
    RejectedRecord.objects.get_or_create(
        author=author,
        envelope_hash=digest,
        defaults={"record_id": kept["id"][:36], "envelope": kept, "reason": reason},
    )
    return "rejected"


@login_not_required
@require_POST
def sync(request: HttpRequest) -> HttpResponse:
    user = request.user
    if not isinstance(user, User):
        return JsonResponse({"error": "signed out"}, status=401)
    try:
        records = json.loads(request.body)["records"]
        envelopes = {str(envelope["id"]): envelope for envelope in records}
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"error": "malformed request"}, status=400)
    if len(records) > MOST_RECORDS:
        return JsonResponse({"error": "too many records"}, status=413)

    results = [
        {"id": key, "status": receive(envelope, user)} for key, envelope in envelopes.items()
    ]
    return JsonResponse({"results": results})
