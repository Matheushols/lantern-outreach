"""Receives the records of the phones. Each one gets its own answer."""

import json
from collections.abc import Mapping

from django.contrib.auth.decorators import login_not_required
from django.db import IntegrityError
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.http import require_POST

from lantern.organization.models import User
from lantern.outreach.content import EncounterData, InvalidContent
from lantern.outreach.models import Encounter
from lantern.outreach.sealing import CannotOpen, open_sealed

MOST_RECORDS = 100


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


def receive(envelope: Mapping[str, object], author: User) -> str | None:
    try:
        store(EncounterData.read(open_sealed(envelope)), author)
    except (CannotOpen, InvalidContent):
        return None  # no answer: the phone keeps the record
    return "saved"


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

    answers = {key: receive(envelope, user) for key, envelope in envelopes.items()}
    results = [{"id": key, "status": status} for key, status in answers.items() if status]
    return JsonResponse({"results": results})
