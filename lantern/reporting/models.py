from __future__ import annotations

from datetime import date

from django.db import models
from django.utils import timezone

from lantern.organization.models import (
    Area,
    OfficeRole,
    OutcomeType,
    Program,
    Role,
    ServiceType,
    User,
)
from lantern.reporting.choices import MeasureKind


class Measure(models.Model):
    """What is counted, with a name that funders and staff recognise."""

    name = models.CharField(max_length=100, unique=True)
    kind = models.CharField("what it counts", max_length=20, choices=MeasureKind)
    service = models.ForeignKey(ServiceType, models.PROTECT, null=True, blank=True)
    area = models.ForeignKey(Area, models.PROTECT, null=True, blank=True)
    outcome = models.ForeignKey(OutcomeType, models.PROTECT, null=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class ContractTarget(models.Model):
    """What a program promised to reach."""

    name = models.CharField(max_length=100, help_text="For example, the funder and the quarter.")
    program = models.ForeignKey(Program, models.PROTECT, related_name="targets")
    measure = models.ForeignKey(Measure, models.PROTECT)
    target = models.PositiveIntegerField()
    starts_on = models.DateField()
    ends_on = models.DateField()

    class Meta:
        ordering = ["-ends_on", "name"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ends_on__gte=models.F("starts_on")),
                name="target_ends_after_it_starts",
            ),
            models.CheckConstraint(
                condition=models.Q(target__gt=0), name="target_is_more_than_zero"
            ),
        ]

    def __str__(self) -> str:
        return self.name

    def runs_on(self, day: date) -> bool:
        return self.starts_on <= day <= self.ends_on


class SavedReport(models.Model):
    """The definition of a report, without figures. Each reader sees what their role allows."""

    name = models.CharField(max_length=100)
    owner = models.ForeignKey(User, models.CASCADE, related_name="reports")
    definition = models.JSONField()
    shared_with = models.CharField(
        max_length=20,
        blank=True,
        choices=[*Role.choices, (OfficeRole.EXECUTIVE.value, OfficeRole.EXECUTIVE.label)],
        help_text="Leave empty to keep it for yourself.",
    )

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    @classmethod
    def readable_by(cls, user: User) -> models.QuerySet[SavedReport]:
        shared = models.Q(shared_with__in=user.roles)
        return cls.objects.filter(models.Q(owner=user) | shared).select_related("owner")


class FrozenReport(models.Model):
    """A report as it was sent. It never changes, whatever is linked or corrected later."""

    title = models.CharField(max_length=100)
    sent_to = models.CharField("sent to", max_length=100)
    question = models.JSONField()
    # Every count, also those that were hidden in the copy that was sent.
    cells = models.JSONField()
    total = models.PositiveIntegerField()
    additive = models.BooleanField()
    frozen_at = models.DateTimeField(default=timezone.now)
    frozen_by = models.ForeignKey(User, models.PROTECT, related_name="+")

    class Meta:
        ordering = ["-frozen_at"]

    def __str__(self) -> str:
        return self.title
