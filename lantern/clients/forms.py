from typing import Any

from django import forms

from lantern.clients.models import Client, Consent, ConsentScope
from lantern.organization.models import Area, Program, Role, User


class ConsentForm(forms.Form):
    agreed = forms.BooleanField(
        label="The person agreed to have a profile",
        help_text="Explain first what is kept, who sees it, and that they can change their mind.",
        error_messages={"required": "Without consent there is no profile. The help continues."},
    )
    sharing = forms.BooleanField(
        required=False,
        label="They also agreed to show it to other programs",
        help_text="Help does not depend on this answer.",
    )
    method = forms.ChoiceField(label="How they agreed", choices=Consent.Method)

    def scopes(self) -> list[str]:
        sharing = [ConsentScope.SHARING] if self.cleaned_data["sharing"] else []
        return [ConsentScope.PROFILE, *sharing]


class ProfileForm(forms.ModelForm[Client]):
    class Meta:
        model = Client
        fields = ["display_name", "birth_date", "basic_needs"]
        labels = {"display_name": "Name or nickname"}
        widgets = {"birth_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}


class FindEncountersForm(forms.Form):
    """The person says where and when. Nothing is suggested, because that would be guessing."""

    area = forms.ModelChoiceField(Area.objects.all())
    day = forms.DateField(
        label="Night or day of the shift", widget=forms.DateInput(attrs={"type": "date"})
    )


class EraseForm(forms.Form):
    confirmation = forms.RegexField(
        r"^ERASE$",
        label="Type ERASE to confirm",
        help_text="This cannot be undone. First check how long the organisation must keep records.",
        error_messages={"invalid": "Type ERASE in capitals."},
    )


class ShareForm(forms.Form):
    program = forms.ModelChoiceField(Program.objects.none(), empty_label=None)

    def __init__(self, client: Client, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        others = Program.objects.filter(is_active=True).exclude(pk__in=client.programs.all())
        self.fields["program"].queryset = others  # type: ignore[attr-defined]


class NewProfileForm(ProfileForm):
    program = forms.ModelChoiceField(Program.objects.none(), empty_label=None)

    def __init__(self, user: User, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        programs = user.programs(Role.CASE_MANAGER, Role.PROGRAM_MANAGER)
        self.fields["program"].queryset = programs  # type: ignore[attr-defined]
