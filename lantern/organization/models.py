from __future__ import annotations

from datetime import timedelta
from typing import Any, ClassVar

import pyotp
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from django.db import models
from django.utils import timezone

from lantern.organization.encryption import decrypt, encrypt


class OfficeRole(models.TextChoices):
    """Roles for the whole organisation. They exclude membership of programs."""

    EXECUTIVE = "executive", "Executive"
    ADMINISTRATOR = "administrator", "Administrator"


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
    second_factor = models.CharField(max_length=200, blank=True, editable=False)
    last_code_step = models.BigIntegerField(default=0, editable=False)

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = ["display_name"]
    objects: ClassVar[UserManager] = UserManager()

    class Meta:
        ordering = ["display_name"]

    def __str__(self) -> str:
        return self.display_name

    @property
    def needs_second_factor(self) -> bool:
        return bool(self.office_role)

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
