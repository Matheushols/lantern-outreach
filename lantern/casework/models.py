from __future__ import annotations

from datetime import timedelta

from django.db import models
from django.db.models import Q
from django.utils import timezone

from lantern.clients.models import Client, managed_clients
from lantern.organization.encryption import decrypt, encrypt
from lantern.organization.models import OutcomeType, Partner, Program, Role, User

LOST_CONTACT_REVIEW = timedelta(days=90)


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
    on_hold_since = models.DateTimeField(null=True)
    closed_at = models.DateTimeField(null=True)
    outcome = models.ForeignKey(OutcomeType, models.PROTECT, null=True)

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
            models.CheckConstraint(
                condition=Q(status="closed", outcome__isnull=False, closed_at__isnull=False)
                | (~Q(status="closed") & Q(outcome=None, closed_at=None)),
                name="a_closed_case_has_an_outcome",
            ),
            models.CheckConstraint(
                condition=Q(status="on_hold") ^ Q(on_hold_since=None),
                name="lost_contact_has_a_date",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.person}, {self.program}"

    @property
    def ready_for_review(self) -> bool:
        """Contact was lost long enough ago for someone to consider closing the case."""
        since = self.on_hold_since
        return since is not None and since <= timezone.now() - LOST_CONTACT_REVIEW

    @property
    def person(self) -> Client:
        """The profile in use, when the original one was merged."""
        return self.client.merged_into or self.client


class CaseNote(models.Model):
    """Written once. A mistake is explained in another note.

    The body of a restricted note is encrypted with a key that is not in the database (R12).
    """

    case = models.ForeignKey(Case, models.CASCADE, related_name="notes")
    author = models.ForeignKey(User, models.PROTECT, related_name="+")
    body = models.TextField()
    restricted = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            # Every text encrypted by the application begins like this.
            models.CheckConstraint(
                condition=Q(restricted=False) | Q(body__startswith="gAAAA"),
                name="restricted_notes_are_encrypted",
            )
        ]

    def __str__(self) -> str:
        return f"Note {self.pk}"

    @classmethod
    def write(cls, case: Case, author: User, body: str, *, restricted: bool) -> CaseNote:
        stored = encrypt(body) if restricted else body
        return cls.objects.create(case=case, author=author, body=stored, restricted=restricted)

    def can_be_read_by(self, user: User) -> bool:
        """A restricted note is for the assigned case manager and the program manager."""
        manages = user.programs(Role.PROGRAM_MANAGER).filter(pk=self.case.program_id).exists()
        return not self.restricted or manages or self.case.manager_id == user.pk

    @property
    def text(self) -> str:
        return decrypt(self.body) if self.restricted else self.body


class Goal(models.Model):
    """Something the person wants to reach. The tasks are the steps."""

    case = models.ForeignKey(Case, models.CASCADE, related_name="goals")
    title = models.CharField("goal", max_length=200)
    reached_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["pk"]

    def __str__(self) -> str:
        return self.title


class Task(models.Model):
    case = models.ForeignKey(Case, models.CASCADE, related_name="tasks")
    goal = models.ForeignKey(Goal, models.SET_NULL, null=True, blank=True, related_name="tasks")
    title = models.CharField("task", max_length=200)
    due_on = models.DateField("due")
    done_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["due_on", "pk"]

    def __str__(self) -> str:
        return self.title

    @property
    def late(self) -> bool:
        return self.done_at is None and self.due_on < timezone.localdate()


class Referral(models.Model):
    """A request to another organisation, followed until there is an answer."""

    class Status(models.TextChoices):
        SENT = "sent", "Sent"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        COMPLETED = "completed", "Help received"

    case = models.ForeignKey(Case, models.CASCADE, related_name="referrals")
    partner = models.ForeignKey(Partner, models.PROTECT)
    reason = models.CharField(max_length=200)
    status = models.CharField(max_length=10, choices=Status, default=Status.SENT)
    sent_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-sent_at"]

    def __str__(self) -> str:
        return f"{self.partner}: {self.reason}"
