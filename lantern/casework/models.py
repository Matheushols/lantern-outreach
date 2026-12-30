from __future__ import annotations

from django.db import models
from django.db.models import Q
from django.utils import timezone

from lantern.clients.models import Client, managed_clients
from lantern.organization.models import Program, Role, User


class CaseStatus(models.TextChoices):
    OPEN = "open", "Waiting for a case manager"
    ACTIVE = "active", "Active"
    ON_HOLD = "on_hold", "Contact lost"
    CLOSED = "closed", "Closed"


class CaseQuerySet(models.QuerySet["Case"]):
    def visible_to(self, user: User) -> CaseQuerySet:
        """Cases of the programs the user manages, while the person consents to a profile."""
        programs = user.programs(Role.CASE_MANAGER, Role.PROGRAM_MANAGER)
        people = managed_clients(user).values("pk")
        person = Q(client__in=people) | Q(client__merged_into__in=people)
        return self.filter(person, program__in=programs)


class Case(models.Model):
    """The work of one program with one person."""

    client = models.ForeignKey(Client, models.CASCADE, related_name="cases")
    program = models.ForeignKey(Program, models.PROTECT, related_name="cases")
    manager = models.ForeignKey(User, models.PROTECT, null=True, related_name="cases")
    status = models.CharField(max_length=10, choices=CaseStatus, default=CaseStatus.OPEN)
    opened_at = models.DateTimeField(default=timezone.now)

    objects = CaseQuerySet.as_manager()

    class Meta:
        ordering = ["-opened_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["client", "program"],
                condition=~Q(status="closed"),
                name="one_current_case_per_program",
            ),
            models.CheckConstraint(
                condition=Q(status="open") | Q(manager__isnull=False),
                name="a_case_in_progress_has_a_manager",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.person}, {self.program}"

    @property
    def person(self) -> Client:
        """The profile in use, when the original one was merged."""
        return self.client.merged_into or self.client


class CaseNote(models.Model):
    """Written once. A mistake is explained in another note."""

    case = models.ForeignKey(Case, models.CASCADE, related_name="notes")
    author = models.ForeignKey(User, models.PROTECT, related_name="+")
    body = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self) -> str:
        return f"Note {self.pk}"
