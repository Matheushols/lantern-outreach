"""The content of an encounter as the phone writes it."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from django.db import transaction

from lantern.organization.models import Area, Partner, ServiceType, Shift
from lantern.outreach.models import Encounter, ServiceGiven

FIELDS = {
    "id",
    "shift",
    "area",
    "recordedBy",
    "recordedAt",
    "services",
    "note",
    "clientHint",
    "followUp",
    "referral",
}


class InvalidContent(Exception):
    """The content cannot be accepted. The message is safe to show: it has no personal data."""


@dataclass(frozen=True)
class EncounterData:
    id: UUID
    shift_id: int
    area_id: int
    recorded_by_id: int
    recorded_at: datetime  # by the clock of the phone
    services: Mapping[int, int]  # type of service -> quantity
    note: str = ""
    client_hint: str = ""
    needs_follow_up: bool = False
    referred_to_id: int | None = None

    @classmethod
    def read(cls, content: object) -> EncounterData:
        """Checks the shape of the content. References are checked by `check_references`."""
        # Anything unexpected is refused, so that a position could not arrive by accident (R06).
        if not isinstance(content, dict) or not content.keys() <= FIELDS:
            raise InvalidContent("Incomplete or malformed content")
        try:
            services = {
                _whole(line["type"]): _whole(line["quantity"]) for line in content["services"]
            }
            data = cls(
                id=UUID(content["id"]),
                shift_id=_whole(content["shift"]),
                area_id=_whole(content["area"]),
                recorded_by_id=_whole(content["recordedBy"]),
                recorded_at=datetime.fromisoformat(content["recordedAt"]),
                services=services,
                note=_text(content.get("note", ""), 500),
                client_hint=_text(content.get("clientHint", ""), 100),
                needs_follow_up=content.get("followUp", False) is True,
                referred_to_id=(
                    _whole(content["referral"]) if content.get("referral") is not None else None
                ),
            )
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise InvalidContent("Incomplete or malformed content") from error
        if not 2000 < data.recorded_at.year < 2200:
            raise InvalidContent("The time is not possible")
        if data.recorded_at.tzinfo is None:
            raise InvalidContent("The time has no time zone")
        if len(services) != len(content["services"]):
            raise InvalidContent("The same service appears twice")
        if not all(1 <= quantity <= 99 for quantity in services.values()):
            raise InvalidContent("A quantity must be between 1 and 99")
        return data

    def check_references(self) -> None:
        """Retired areas and services are accepted: the phone may have been offline for hours."""
        shift = Shift.objects.filter(pk=self.shift_id, workers=self.recorded_by_id)
        if not shift.exists():
            raise InvalidContent("The author did not take part in this shift")
        if not Area.objects.filter(pk=self.area_id).exists():
            raise InvalidContent("Unknown area")
        if ServiceType.objects.filter(pk__in=self.services).count() != len(self.services):
            raise InvalidContent("Unknown service")
        partner = self.referred_to_id
        if partner is not None and not Partner.objects.filter(pk=partner).exists():
            raise InvalidContent("Unknown partner")

    @property
    def content_hash(self) -> str:
        """Covers what was recorded, not the envelope, which is different every time."""
        content = [
            self.shift_id,
            self.area_id,
            self.recorded_by_id,
            self.recorded_at.timestamp(),
            sorted(self.services.items()),
            self.note,
            self.client_hint,
            self.needs_follow_up,
            self.referred_to_id,
        ]
        return hashlib.sha256(json.dumps(content).encode()).hexdigest()

    @transaction.atomic
    def save(self, clock_correction: timedelta = timedelta()) -> Encounter:
        """Stores the encounter and its services. Fails if the identifier already exists."""
        encounter = Encounter.objects.create(
            id=self.id,
            shift_id=self.shift_id,
            area_id=self.area_id,
            recorded_by_id=self.recorded_by_id,
            recorded_at=self.recorded_at + clock_correction,
            phone_recorded_at=self.recorded_at if clock_correction else None,
            content_hash=self.content_hash,
            note=self.note,
            client_hint=self.client_hint,
            needs_follow_up=self.needs_follow_up,
            referred_to_id=self.referred_to_id,
        )
        ServiceGiven.objects.bulk_create(
            ServiceGiven(encounter=encounter, type_id=service, quantity=quantity)
            for service, quantity in self.services.items()
        )
        return encounter


def _whole(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not 0 < value < 2**63:
        raise ValueError
    return value


def _text(value: object, limit: int) -> str:
    if not isinstance(value, str) or len(value) > limit or "\x00" in value:
        raise ValueError
    return value.strip()
