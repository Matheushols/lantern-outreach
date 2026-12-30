from __future__ import annotations

from django.db import models
from django.utils import timezone

from lantern.organization.models import Program, Role, User


class ImportBatch(models.Model):
    """One file from the old spreadsheets, from its arrival to the signature of a manager."""

    class Status(models.TextChoices):
        STAGED = "staged", "Waiting for the columns"
        CHECKED = "checked", "Checked"

    name = models.CharField(max_length=200)
    program = models.ForeignKey(Program, models.PROTECT, related_name="+")
    columns = models.JSONField()
    # Which column has each field, how dates are written, and what each old word means today.
    mapping = models.JSONField(default=dict)
    status = models.CharField(max_length=10, choices=Status, default=Status.STAGED)
    created_by = models.ForeignKey(User, models.PROTECT, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.name

    @classmethod
    def managed_by(cls, user: User) -> models.QuerySet[ImportBatch]:
        return cls.objects.filter(program__in=user.programs(Role.PROGRAM_MANAGER))


class StagingRow(models.Model):
    """A row exactly as it came, so that any figure can be traced to its source."""

    batch = models.ForeignKey(ImportBatch, models.CASCADE, related_name="rows")
    number = models.PositiveIntegerField()  # the same number that the spreadsheet shows
    data = models.JSONField()
    content = models.JSONField(null=True)  # what was understood, when there is no problem
    problems = models.JSONField(default=list)  # pairs of column and problem

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(fields=["batch", "number"], name="one_row_per_number")
        ]

    def __str__(self) -> str:
        return f"Row {self.number}"

    def cells(self) -> list[str]:
        """The values in the order of the file, which the database does not keep."""
        return [self.data[column] for column in self.batch.columns]
