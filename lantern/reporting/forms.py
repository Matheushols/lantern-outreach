from typing import Any

from django import forms

from lantern.organization.models import Role, User
from lantern.reporting.choices import MeasureKind
from lantern.reporting.models import ContractTarget, Measure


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
