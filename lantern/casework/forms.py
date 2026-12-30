from typing import Any

from django import forms

from lantern.casework.life_cycle import possible_managers
from lantern.casework.models import Case, CaseNote
from lantern.organization.models import User


class AssignForm(forms.Form):
    manager = forms.ModelChoiceField(User.objects.none(), label="Case manager", empty_label=None)

    def __init__(self, case: Case, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["manager"].queryset = possible_managers(case.program)  # type: ignore[attr-defined]
        self.initial["manager"] = case.manager_id


class NoteForm(forms.ModelForm[CaseNote]):
    class Meta:
        model = CaseNote
        fields = ["body"]
        labels = {"body": "New note"}
        help_texts = {"body": "Write what the person could read. Notes cannot be changed later."}
