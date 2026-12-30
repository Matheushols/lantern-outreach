from typing import Any

from django import forms

from lantern.casework.life_cycle import possible_managers
from lantern.casework.models import Case, Goal, Referral, Task
from lantern.organization.models import OutcomeType, Partner, User


class AssignForm(forms.Form):
    manager = forms.ModelChoiceField(User.objects.none(), label="Case manager", empty_label=None)

    def __init__(self, case: Case, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["manager"].queryset = possible_managers(case.program)  # type: ignore[attr-defined]
        self.initial["manager"] = case.manager_id


class NoteForm(forms.Form):
    body = forms.CharField(
        label="New note",
        max_length=10_000,
        widget=forms.Textarea,
        help_text="Write what the person could read. Notes cannot be changed later.",
    )
    restricted = forms.BooleanField(
        required=False,
        label="Restricted",
        help_text="Only the assigned case manager and the program manager can read it.",
    )


class GoalForm(forms.ModelForm[Goal]):
    prefix = "goal"

    class Meta:
        model = Goal
        fields = ["title"]


class TaskForm(forms.ModelForm[Task]):
    prefix = "task"

    class Meta:
        model = Task
        fields = ["title", "due_on", "goal"]
        widgets = {"due_on": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, case: Case, *args: Any, **kwargs: Any) -> None:
        kwargs["instance"] = Task(case=case)
        super().__init__(*args, **kwargs)
        self.fields["goal"].queryset = case.goals.filter(reached_at=None)  # type: ignore[attr-defined]


class ReferralForm(forms.ModelForm[Referral]):
    prefix = "referral"
    partner = forms.ModelChoiceField(Partner.objects.filter(is_active=True))

    class Meta:
        model = Referral
        fields = ["partner", "reason"]


class ReferralStatusForm(forms.ModelForm[Referral]):
    class Meta:
        model = Referral
        fields = ["status"]


class CloseForm(forms.Form):
    outcome = forms.ModelChoiceField(OutcomeType.objects.filter(is_active=True))
