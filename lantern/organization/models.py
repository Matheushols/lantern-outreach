from __future__ import annotations

from datetime import datetime, timedelta
from functools import cached_property
from typing import Any, ClassVar

import pyotp
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q, QuerySet
from django.utils import timezone

from lantern.organization.encryption import decrypt, encrypt


class OfficeRole(models.TextChoices):
    """Roles for the whole organisation. They exclude membership of programs."""

    EXECUTIVE = "executive", "Executive"
    ADMINISTRATOR = "administrator", "Administrator"


class Role(models.TextChoices):
    """Roles inside one program."""

    OUTREACH_WORKER = "outreach_worker", "Outreach worker"
    CASE_MANAGER = "case_manager", "Case manager"
    PROGRAM_MANAGER = "program_manager", "Program manager"


class UserManager(BaseUserManager["User"]):
    def create_user(self, username: str, password: str | None = None, **fields: Any) -> User:
        user = self.model(username=self.model.normalize_username(username), **fields)
        user.set_password(password)
        user.save()
        return user


class User(AbstractBaseUser):
    username = models.CharField(max_length=50, unique=True)
    display_name = models.CharField("name", max_length=100)
    office_role = models.CharField(
        max_length=20,
        choices=OfficeRole,
        blank=True,
        help_text="Leave empty for people who work in programs.",
    )
    is_active = models.BooleanField("can sign in", default=True)
    must_change_password = models.BooleanField(default=False, editable=False)
    second_factor = models.CharField(max_length=200, blank=True, editable=False)
    last_code_step = models.BigIntegerField(default=0, editable=False)

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = ["display_name"]
    objects: ClassVar[UserManager] = UserManager()

    class Meta:
        ordering = ["display_name"]

    def __str__(self) -> str:
        return self.display_name

    @cached_property
    def roles(self) -> frozenset[str]:
        """An office role stands alone: it never adds to what a program would allow."""
        if self.office_role:
            return frozenset({self.office_role})
        return frozenset(
            self.memberships.filter(program__is_active=True).values_list("role", flat=True)
        )

    def programs(self, *roles: Role) -> QuerySet[Program]:
        """Active programs where the user has one of these roles, or any role when none is given."""
        if self.office_role:
            return Program.objects.none()
        memberships = self.memberships.filter(role__in=roles or Role.values)
        return Program.objects.filter(is_active=True, pk__in=memberships.values("program"))

    @property
    def needs_second_factor(self) -> bool:
        return bool(self.roles - {Role.OUTREACH_WORKER})

    def set_second_factor(self, secret: str) -> None:
        self.second_factor = encrypt(secret) if secret else ""
        self.last_code_step = 0
        self.save(update_fields=["second_factor", "last_code_step"])

    def accepts_code(self, code: str) -> bool:
        """Checks a code of the authenticator app. Each one works only once."""
        step = code_step(decrypt(self.second_factor), code)
        if step is None:
            return False
        # A single statement, so that two simultaneous requests cannot use the same code.
        newer = User.objects.filter(pk=self.pk, last_code_step__lt=step)
        return newer.update(last_code_step=step) == 1


class Program(models.Model):
    name = models.CharField(max_length=100, unique=True)
    is_active = models.BooleanField("in use", default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Membership(models.Model):
    user = models.ForeignKey(User, models.CASCADE, related_name="memberships")
    program = models.ForeignKey(Program, models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=20, choices=Role)

    class Meta:
        ordering = ["program__name"]
        constraints = [
            models.UniqueConstraint(fields=["user", "program"], name="one_role_per_program")
        ]

    def __str__(self) -> str:
        return f"{self.program}: {self.get_role_display()}"


def validate_boundary(boundary: object) -> None:
    """Accepts a GeoJSON polygon: longitude and latitude, first and last points equal."""
    try:
        valid = boundary["type"] == "Polygon" and all(  # type: ignore[index]
            len(ring) >= 4
            and ring[0] == ring[-1]
            and all(-180 <= x <= 180 and -90 <= y <= 90 for x, y in ring)
            for ring in boundary["coordinates"]  # type: ignore[index]
        )
    except (KeyError, TypeError, ValueError):
        valid = False
    if not valid:
        raise ValidationError("This is not a GeoJSON polygon.")


class Area(models.Model):
    name = models.CharField(max_length=100, unique=True)
    boundary = models.JSONField(
        null=True,
        blank=True,
        validators=[validate_boundary],
        help_text="Optional GeoJSON polygon. With it, the phone can suggest the area.",
    )
    is_active = models.BooleanField("in use", default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class ServiceType(models.Model):
    name = models.CharField(max_length=60, unique=True)
    position = models.PositiveSmallIntegerField(
        default=100, help_text="The lowest numbers come first on the phone."
    )
    is_active = models.BooleanField("in use", default=True)

    class Meta:
        ordering = ["position", "name"]

    def __str__(self) -> str:
        return self.name


class Partner(models.Model):
    """Another organisation that receives referrals."""

    name = models.CharField(max_length=100, unique=True)
    is_active = models.BooleanField("in use", default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class ShiftQuerySet(models.QuerySet["Shift"]):
    def visible_to(self, user: User) -> ShiftQuerySet:
        """Workers see the shifts they took part in. Managers see those of their programs."""
        managed = user.programs(Role.CASE_MANAGER, Role.PROGRAM_MANAGER)
        own = Q(program__in=user.programs(), pk__in=user.shifts.values("pk"))
        return self.filter(Q(program__in=managed) | own)

    def open(self) -> ShiftQuerySet:
        return self.filter(ended_at=None)


class Shift(models.Model):
    program = models.ForeignKey(Program, models.PROTECT, related_name="shifts")
    workers = models.ManyToManyField(User, related_name="shifts")
    starts_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    # The day the shift started. Everything in the shift counts on it, even after midnight (R04).
    service_date = models.DateField(editable=False, db_index=True)

    objects = ShiftQuerySet.as_manager()

    class Meta:
        ordering = ["-starts_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(ended_at=None) | Q(ended_at__gte=models.F("starts_at")),
                name="shift_ends_after_it_starts",
            )
        ]

    def __str__(self) -> str:
        return f"{self.program}, {self.service_date:%d %B %Y}"

    @classmethod
    def start(cls, program: Program, worker: User, starts_at: datetime) -> Shift:
        day = timezone.localdate(starts_at)
        shift = cls.objects.create(program=program, starts_at=starts_at, service_date=day)
        shift.workers.add(worker)
        return shift


class OutcomeType(models.Model):
    """How a case can end, in the words of the organisation and its funders."""

    name = models.CharField(max_length=100, unique=True)
    is_active = models.BooleanField("in use", default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class AuditEntry(models.Model):
    """Who did what. It holds identifiers only, never names or contents (R14).

    There is no foreign key, so an entry survives whatever it refers to. The database refuses
    to change or delete entries.
    """

    user_id = models.BigIntegerField(null=True, db_index=True)
    action = models.CharField(max_length=40)
    object_type = models.CharField(max_length=40)
    object_id = models.CharField(max_length=40)
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-occurred_at", "-pk"]
        indexes = [models.Index(fields=["object_type", "object_id"])]

    def __str__(self) -> str:
        return f"{self.user_id} {self.action} {self.object_type} {self.object_id}"

    @classmethod
    def record(cls, user: User | None, action: str, subject: models.Model) -> None:
        cls.objects.create(
            user_id=user.pk if user else None,
            action=action,
            object_type=subject._meta.model_name or "",
            object_id=str(subject.pk),
        )


def code_step(secret: str, code: str) -> int | None:
    """Finds the 30-second step of a code, allowing one step of difference between clocks."""
    current = int(timezone.now().timestamp()) // 30
    for step in (current - 1, current, current + 1):
        if pyotp.TOTP(secret).verify(code, for_time=step * 30, valid_window=0):
            return step
    return None


class SignInFailure(models.Model):
    """A failed attempt. Too many in a short time block the name for a while."""

    LIMIT = 5
    WINDOW = timedelta(minutes=15)

    username = models.CharField(max_length=50, db_index=True)
    occurred_at = models.DateTimeField(default=timezone.now)

    def __str__(self) -> str:
        return f"{self.occurred_at:%Y-%m-%d %H:%M}"

    @classmethod
    def blocks(cls, username: str) -> bool:
        since = timezone.now() - cls.WINDOW
        return cls.objects.filter(username=username, occurred_at__gt=since).count() >= cls.LIMIT

    @classmethod
    def register(cls, username: str) -> None:
        cls.objects.filter(occurred_at__lt=timezone.now() - timedelta(days=1)).delete()
        cls.objects.create(username=username)

    @classmethod
    def forget(cls, username: str) -> None:
        cls.objects.filter(username=username).delete()
