from __future__ import annotations

from typing import Any

from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import TrigramWordSimilarity
from django.db import models
from django.db.models.functions import Greatest
from django.utils import timezone

from lantern.clients.names import normalise
from lantern.organization.models import Program, Role, User
from lantern.outreach.models import Encounter


class ClientStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    RESTRICTED = "restricted", "Imported without consent"
    WITHDRAWN = "withdrawn", "Consent withdrawn"
    MERGED = "merged", "Merged into another profile"


WITHOUT_CONSENT = [ClientStatus.WITHDRAWN, ClientStatus.RESTRICTED]

# Low on purpose: a wrong suggestion costs a glance, a missing one costs a second profile.
LEAST_SIMILARITY = 0.3


class ClientQuerySet(models.QuerySet["Client"]):
    def in_programs(self, programs: models.QuerySet[Program]) -> ClientQuerySet:
        """Includes who arrived in a program through a profile that was merged later."""
        merged = models.Q(merged_profiles__programs__in=programs)
        return self.filter(models.Q(programs__in=programs) | merged)

    def visible_to(self, user: User) -> ClientQuerySet:
        """The only door to the clients: those of the programs the user belongs to (R11).

        A test fails if a page reads clients in any other way.
        """
        reachable = Client.objects.in_programs(user.programs())
        return self.filter(status=ClientStatus.ACTIVE, pk__in=reachable.values("pk"))

    def without_consent(self, user: User) -> ClientQuerySet:
        """Profiles out of daily use. Only program managers reach them, to act on the consent."""
        reachable = Client.objects.in_programs(user.programs(Role.PROGRAM_MANAGER))
        return self.filter(status__in=WITHOUT_CONSENT, pk__in=reachable.values("pk"))

    def named(self, name: str) -> ClientQuerySet:
        """People with a similar name, the most similar first. "Jon Smyth" finds "John Smith"."""
        wanted = normalise(name)
        if not wanted:
            return self.none()
        # The names of merged profiles still lead to the person.
        names = [TrigramWordSimilarity(wanted, "search_name")]
        merged = Client.objects.filter(merged_into=models.OuterRef("pk"))
        merged = merged.annotate(similarity=TrigramWordSimilarity(wanted, "search_name"))
        best = merged.order_by("-similarity").values("similarity")[:1]
        similar = self.annotate(similarity=Greatest(*names, models.Subquery(best)))
        return similar.filter(
            models.Q(similarity__gte=LEAST_SIMILARITY) | models.Q(search_name__contains=wanted)
        ).order_by("-similarity", "display_name")


def managed_clients(user: User) -> ClientQuerySet:
    """Clients of the programs where the user is a case manager or a program manager."""
    managed = user.programs(Role.CASE_MANAGER, Role.PROGRAM_MANAGER)
    reachable = Client.objects.in_programs(managed)
    return Client.objects.visible_to(user).filter(pk__in=reachable.values("pk"))


def comparable_clients(user: User) -> ClientQuerySet:
    """Who a program manager may compare: also the old profiles that were imported."""
    reachable = Client.objects.in_programs(user.programs(Role.PROGRAM_MANAGER))
    statuses = [ClientStatus.ACTIVE, ClientStatus.RESTRICTED]
    return Client.objects.filter(status__in=statuses, pk__in=reachable.values("pk"))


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
    # Always the final profile, never one that is merged itself.
    merged_into = models.ForeignKey(
        "self", models.CASCADE, null=True, editable=False, related_name="merged_profiles"
    )
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    objects = ClientQuerySet.as_manager()

    class Meta:
        ordering = ["display_name", "pk"]
        indexes = [
            GinIndex(fields=["search_name"], opclasses=["gin_trgm_ops"], name="similar_names")
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status="merged") ^ models.Q(merged_into=None),
                name="merged_profiles_point_to_another",
            )
        ]

    def __str__(self) -> str:
        return self.display_name

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.search_name = normalise(self.display_name)
        super().save(*args, **kwargs)

    def family(self) -> ClientQuerySet:
        """The profile and those merged into it. Each one keeps its own data."""
        return Client.objects.filter(models.Q(pk=self.pk) | models.Q(merged_into=self.pk))

    def agreed_to(self, scope: ConsentScope) -> bool:
        return self.consents.filter(scope=scope, withdrawn_at=None).exists()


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


class LinkOrigin(models.TextChoices):
    RECORDED = "recorded", "Named when it was recorded"
    RECOGNISED = "recognised", "Recognised later by the person"
    IMPORTED = "imported", "Imported from an old spreadsheet"


class EncounterLink(models.Model):
    """Says that an encounter was with a client. It can be undone, and is never deleted."""

    encounter = models.ForeignKey(Encounter, models.CASCADE, related_name="links")
    client = models.ForeignKey(Client, models.CASCADE, related_name="links")
    origin = models.CharField(max_length=12, choices=LinkOrigin)
    linked_by = models.ForeignKey(User, models.PROTECT, related_name="+")
    linked_at = models.DateTimeField(default=timezone.now)
    undone_at = models.DateTimeField(null=True, blank=True)
    undone_by = models.ForeignKey(User, models.PROTECT, null=True, related_name="+")

    class Meta:
        ordering = ["-linked_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["encounter"],
                condition=models.Q(undone_at=None),
                name="one_active_link_per_encounter",
            ),
            models.CheckConstraint(
                condition=models.Q(origin__in=LinkOrigin.values), name="known_link_origin"
            ),
        ]

    def __str__(self) -> str:
        return self.get_origin_display()


class DuplicatePair(models.Model):
    """Two profiles that may be the same person. Only a person decides (R10)."""

    class Decision(models.TextChoices):
        WAITING = "", "Waiting"
        DIFFERENT = "different", "Different people"
        SAME = "same", "The same person"

    first = models.ForeignKey(Client, models.CASCADE, related_name="+")
    second = models.ForeignKey(Client, models.CASCADE, related_name="+")
    similarity = models.FloatField()
    decision = models.CharField(max_length=10, choices=Decision, blank=True)
    decided_by = models.ForeignKey(User, models.PROTECT, null=True, related_name="+")
    decided_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["-similarity", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["first", "second"], name="one_entry_per_pair"),
            models.CheckConstraint(
                condition=models.Q(first__lt=models.F("second")), name="pair_in_order"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.first_id} and {self.second_id}"

    def decide(self, decision: str, author: User) -> None:
        self.decision, self.decided_by, self.decided_at = decision, author, timezone.now()
        self.save(update_fields=["decision", "decided_by", "decided_at"])


class ClientMerge(models.Model):
    """The decision that two profiles are the same person."""

    kept = models.ForeignKey(Client, models.CASCADE, related_name="+")
    merged = models.ForeignKey(Client, models.CASCADE, related_name="merges")
    status_before = models.CharField(max_length=10, choices=ClientStatus)
    merged_by = models.ForeignKey(User, models.PROTECT, related_name="+")
    merged_at = models.DateTimeField(default=timezone.now)
    undone_at = models.DateTimeField(null=True, blank=True)
    undone_by = models.ForeignKey(User, models.PROTECT, null=True, related_name="+")

    class Meta:
        ordering = ["-merged_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["merged"],
                condition=models.Q(undone_at=None),
                name="merged_into_one_at_a_time",
            )
        ]

    def __str__(self) -> str:
        return f"{self.merged_id} into {self.kept_id}"
