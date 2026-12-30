from typing import Any

from django import forms

from lantern.migration.checking import DATE_FORMATS, FIELDS, REQUIRED, old_words
from lantern.migration.models import ImportBatch
from lantern.organization.models import Area, Program, Role, ServiceType, User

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


class ApproveForm(forms.Form):
    rows = forms.IntegerField(
        label="How many rows does the spreadsheet have?",
        help_text="Count them there, without the row of titles. The two numbers have to agree.",
        min_value=1,
    )
    leave_out = forms.BooleanField(
        label="I read the list of problems, and those rows can stay out", required=False
    )


class ColumnsForm(forms.Form):
    """Which column has each field."""

    date_format = forms.ChoiceField(
        label="How dates are written",
        choices=DATE_FORMATS.items(),
        help_text="01/02/2025 is two different days, so this is never guessed.",
    )

    def __init__(self, batch: ImportBatch, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        chosen = batch.mapping.get("columns", {})
        self.initial["date_format"] = batch.mapping.get("date_format")
        for field, label in FIELDS.items():
            required = field in REQUIRED
            empty = [("", "Choose" if required else "Not in the file")]
            self.fields[field] = forms.ChoiceField(
                label=label,
                required=required,
                choices=[*empty, *((column, column) for column in batch.columns)],
                initial=chosen.get(field, ""),
            )

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        used = [data[field] for field in FIELDS if data.get(field)]
        if len(set(used)) < len(used):
            raise forms.ValidationError("The same column was chosen twice.")
        return data

    def mapping(self) -> dict[str, Any]:
        columns = {field: self.cleaned_data[field] for field in FIELDS if self.cleaned_data[field]}
        return {"columns": columns, "date_format": self.cleaned_data["date_format"]}


class WordsForm(forms.Form):
    """What each old word means today. A word without an answer is a problem of its rows."""

    def __init__(self, batch: ImportBatch, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.names: dict[str, tuple[str, str]] = {}
        lists = {"area": Area.objects.all(), "services": ServiceType.objects.all()}
        for field, words in old_words(batch).items():
            choices = [("", "Nothing in the list")]
            choices += [(str(item.pk), str(item)) for item in lists[field]]
            for index, word in enumerate(words):
                name = f"{field}_{index}"
                self.names[name] = (field, word)
                self.fields[name] = forms.TypedChoiceField(
                    label=f"{FIELDS[field]}: “{word}”",
                    choices=choices,
                    coerce=int,
                    empty_value=None,
                    required=False,
                    initial=batch.mapping["words"][field].get(word, ""),
                )

    def words(self) -> dict[str, dict[str, int]]:
        found: dict[str, dict[str, int]] = {"area": {}, "services": {}}
        for name, (field, word) in self.names.items():
            if self.cleaned_data[name] is not None:
                found[field][word] = self.cleaned_data[name]
        return found
