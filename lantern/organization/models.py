from __future__ import annotations

from datetime import timedelta
from typing import Any, ClassVar

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from django.db import models
from django.utils import timezone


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

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = ["display_name"]
    objects: ClassVar[UserManager] = UserManager()

    class Meta:
        ordering = ["display_name"]

    def __str__(self) -> str:
        return self.display_name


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
