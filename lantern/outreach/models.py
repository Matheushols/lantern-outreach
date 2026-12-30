from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any

from django.db import models
from django.utils import timezone

from lantern.organization.models import Area, Partner, ServiceType, Shift, User


class EncounterQuerySet(models.QuerySet["Encounter"]):
    def visible_to(self, user: User) -> EncounterQuerySet:
        return self.filter(shift__in=Shift.objects.visible_to(user))

    def between(self, first: date, last: date) -> EncounterQuerySet:
        """Encounters that count in these days. The shift decides, not the clock (R04)."""
        return self.filter(shift__service_date__range=(first, last))


class Encounter(models.Model):
    """Something that happened with one person in the street, known or not (R01).

    It never says who the person was: that is the work of a link, in another module.
    """

    id = models.UUIDField(primary_key=True)  # created on the phone
    shift = models.ForeignKey(Shift, models.PROTECT, related_name="encounters")
    area = models.ForeignKey(Area, models.PROTECT)
    recorded_by = models.ForeignKey(User, models.PROTECT, related_name="encounters")
    recorded_at = models.DateTimeField()
    # The time shown by the phone, when its clock was wrong and `recorded_at` was corrected.
    phone_recorded_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(default=timezone.now)
    content_hash = models.CharField(max_length=64)
    note = models.CharField(max_length=500, blank=True)
    # What the worker typed about a known person. It is cleared once someone settles the match.
    client_hint = models.CharField(max_length=100, blank=True)
    needs_follow_up = models.BooleanField(default=False)
    referred_to = models.ForeignKey(Partner, models.PROTECT, null=True, blank=True)

    objects = EncounterQuerySet.as_manager()

    class Meta:
        ordering = ["recorded_at"]

    def __str__(self) -> str:
        return f"Encounter in {self.area}"

    def content(self) -> dict[str, Any]:
        """The part that can be corrected, readable without looking up anything else."""
        return {
            "area": self.area.name,
            "services": [str(line) for line in self.services.select_related("type")],
            "note": self.note,
            "referred_to": self.referred_to.name if self.referred_to else "",
            "needs_follow_up": self.needs_follow_up,
        }


class ServiceGiven(models.Model):
    encounter = models.ForeignKey(Encounter, models.CASCADE, related_name="services")
    type = models.ForeignKey(ServiceType, models.PROTECT)
    quantity = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["type__position", "type__name"]
        constraints = [
            models.UniqueConstraint(fields=["encounter", "type"], name="one_line_per_service"),
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1, quantity__lte=99), name="reasonable_quantity"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.type} × {self.quantity}" if self.quantity > 1 else str(self.type)


class EncounterRevision(models.Model):
    """The content that a correction replaced (R05)."""

    encounter = models.ForeignKey(Encounter, models.CASCADE, related_name="revisions")
    replaced = models.JSONField()
    reason = models.CharField(max_length=200)
    author = models.ForeignKey(User, models.PROTECT, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self) -> str:
        return self.reason


class RejectedRecord(models.Model):
    """A record that could not be accepted. It stays sealed until a supervisor settles it."""

    class Settlement(models.TextChoices):
        SAVED = "saved", "Saved"
        SEPARATE = "separate", "Saved as a separate encounter"
        DISCARDED = "discarded", "Discarded"

    clock_correction = models.DurationField(default=timedelta)
    record_id = models.CharField(max_length=36)
    author = models.ForeignKey(User, models.PROTECT, related_name="+")
    envelope = models.JSONField()  # emptied once the record is settled
    envelope_hash = models.CharField(max_length=64)
    reason = models.CharField(max_length=100)
    received_at = models.DateTimeField(default=timezone.now)
    settlement = models.CharField(max_length=10, choices=Settlement, blank=True)
    settled_by = models.ForeignKey(User, models.PROTECT, null=True, related_name="+")
    settled_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["received_at"]
        constraints = [
            # The phone may send it again before it hears the answer.
            models.UniqueConstraint(fields=["author", "envelope_hash"], name="rejected_only_once")
        ]

    def __str__(self) -> str:
        return self.reason


class Phone(models.Model):
    """A device that opened the field app. A signed cookie tells which one is asking."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    user = models.ForeignKey(User, models.PROTECT, related_name="phones")  # the last to use it
    kind = models.CharField(max_length=20)
    session_key = models.CharField(max_length=40)
    first_seen_at = models.DateTimeField(default=timezone.now)
    last_sync_at = models.DateTimeField(null=True)
    blocked_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["user__display_name", "-first_seen_at"]

    def __str__(self) -> str:
        return f"{self.kind} of {self.user}"
