from typing import Any

from django import forms
from django.utils import timezone

from lantern.organization.models import Area, Program, Role, User
from lantern.reporting.choices import Dimension, MeasureKind
from lantern.reporting.measures import Question, Scope
from lantern.reporting.models import ContractTarget, Measure
from lantern.reporting.periods import Period, days_of


class MeasureForm(forms.ModelForm[Measure]):
    class Meta:
        model = Measure
        fields = ["name", "kind", "service", "area", "outcome"]
        help_texts = {
            "service": "Only encounters with this service. Leave empty for all.",
            "area": "Leave empty for all.",
            "outcome": "Only for cases closed.",
        }

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        about_cases = data.get("kind") == MeasureKind.OUTCOMES
        if about_cases and (data.get("service") or data.get("area")):
            raise forms.ValidationError("Cases have no area and no type of service.")
        if not about_cases and data.get("outcome"):
            raise forms.ValidationError("Only cases closed have an outcome.")
        return data


class TargetForm(forms.ModelForm[ContractTarget]):
    class Meta:
        model = ContractTarget
        fields = ["name", "program", "measure", "target", "starts_on", "ends_on"]
        widgets = {
            name: forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
            for name in ("starts_on", "ends_on")
        }

    def __init__(self, user: User, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["program"].queryset = user.programs(Role.PROGRAM_MANAGER)  # type: ignore[attr-defined]

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        first, last = data.get("starts_on"), data.get("ends_on")
        if first and last and last < first:
            raise forms.ValidationError("The target ends before it starts.")
        return data


class FilterForm(forms.Form):
    """Period and filters. Without an answer, the current quarter of everything in reach."""

    period = forms.ChoiceField(choices=Period, initial=Period.THIS_QUARTER, required=False)
    first = forms.DateField(
        required=False, label="From", widget=forms.DateInput(attrs={"type": "date"})
    )
    last = forms.DateField(
        required=False, label="To", widget=forms.DateInput(attrs={"type": "date"})
    )
    program = forms.ModelChoiceField(Program.objects.none(), required=False, empty_label="All")
    area = forms.ModelChoiceField(Area.objects.all(), required=False, empty_label="All")

    def __init__(self, user: User, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.scope = Scope.of(user)
        reachable = self.scope.programs | self.scope.own_programs
        programs = Program.objects.filter(pk__in=reachable)
        self.fields["program"].queryset = programs  # type: ignore[attr-defined]

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        if self.errors:
            return data
        period = Period(data.get("period") or Period.THIS_QUARTER)
        if period != Period.CUSTOM:
            data["first"], data["last"] = days_of(period, timezone.localdate())
        elif not data.get("first") or not data.get("last"):
            raise forms.ValidationError("Choose both dates.")
        elif data["last"] < data["first"]:
            raise forms.ValidationError("The period ends before it starts.")
        return data

    def question(self, kind: MeasureKind, *group_by: Dimension) -> Question:
        data = self.cleaned_data
        return Question(
            kind=kind,
            first=data["first"],
            last=data["last"],
            scope=self.scope,
            group_by=group_by,
            program=data["program"].pk if data["program"] else None,
            area=data["area"].pk if data["area"] else None,
        )
