from __future__ import annotations

from typing import Any

from django.db import models
from django.utils import timezone

from lantern.clients.names import normalise
from lantern.organization.models import Program, User


class ClientStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    WITHDRAWN = "withdrawn", "Consent withdrawn"


class Client(models.Model):
    """A person who agreed to have a profile (R07).

    The database refuses an active profile without a consent in force, whatever the code does.
    """

    display_name = models.CharField("name", max_length=100)
    search_name = models.CharField(max_length=200, editable=False)
    birth_date = models.DateField(null=True, blank=True)
    basic_needs = models.CharField(
        max_length=200, blank=True, help_text="Outreach workers can read this. Keep it practical."
    )
    status = models.CharField(
        max_length=10, choices=ClientStatus, default=ClientStatus.ACTIVE, editable=False
    )
    programs = models.ManyToManyField(Program, related_name="clients")
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["display_name", "pk"]

    def __str__(self) -> str:
        return self.display_name

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.search_name = normalise(self.display_name)
        super().save(*args, **kwargs)


class ConsentScope(models.TextChoices):
    PROFILE = "profile", "Keep a profile and link encounters to it"
    SHARING = "sharing", "Show the profile to other programs of the organisation"


class Consent(models.Model):
    """What was agreed, how and when."""

    class Method(models.TextChoices):
        SPOKEN = "spoken", "Spoken"
        SIGNED = "signed", "Signed form"

    client = models.ForeignKey(Client, models.CASCADE, related_name="consents")
    scope = models.CharField(max_length=10, choices=ConsentScope)
    method = models.CharField(max_length=10, choices=Method)
    given_at = models.DateTimeField(default=timezone.now)
    recorded_by = models.ForeignKey(User, models.PROTECT, related_name="+")
    withdrawn_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["given_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["client", "scope"],
                condition=models.Q(withdrawn_at=None),
                name="one_consent_in_force_per_scope",
            )
        ]

    def __str__(self) -> str:
        return self.get_scope_display()
