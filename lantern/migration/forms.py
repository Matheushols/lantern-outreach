from typing import Any

from django import forms

from lantern.organization.models import Program, Role, User

MOST_BYTES = 20 * 1024 * 1024


class UploadForm(forms.Form):
    program = forms.ModelChoiceField(Program.objects.none(), empty_label=None)
    file = forms.FileField(label="CSV file", help_text="One row for each encounter.")

    def __init__(self, user: User, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["program"].queryset = user.programs(Role.PROGRAM_MANAGER)  # type: ignore[attr-defined]

    def clean_file(self) -> Any:
        file = self.cleaned_data["file"]
        if file.size > MOST_BYTES:
            raise forms.ValidationError("The file is too large. Divide it by year.")
        return file
