from datetime import datetime, timedelta
from typing import Any

from django import forms
from django.contrib.auth import authenticate
from django.forms import BaseInlineFormSet, inlineformset_factory
from django.utils import timezone

from lantern.organization.models import (
    Area,
    Membership,
    OutcomeType,
    Partner,
    Program,
    ServiceType,
    SignInFailure,
    User,
)


class CodeForm(forms.Form):
    code = forms.RegexField(
        r"^\d{6}$",
        label="Code",
        help_text="The six digits shown by the authenticator app.",
        error_messages={"invalid": "The code has six digits."},
        widget=forms.TextInput(
            attrs={"inputmode": "numeric", "autocomplete": "one-time-code", "autofocus": True}
        ),
    )


class SignInForm(forms.Form):
    username = forms.CharField(
        max_length=50,
        widget=forms.TextInput(
            attrs={"autocomplete": "username", "autocapitalize": "none", "autofocus": True}
        ),
    )
    password = forms.CharField(
        strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "current-password"})
    )
    user: User | None = None

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        username, password = data.get("username"), data.get("password")
        if not username or not password:
            return data
        if SignInFailure.blocks(username):
            raise forms.ValidationError("Too many attempts. Try again in 15 minutes.")
        user = authenticate(username=username, password=password)
        if not isinstance(user, User):
            SignInFailure.register(username)
            # The same answer for a wrong name and a wrong password.
            raise forms.ValidationError("The username or the password is not correct.")
        self.user = user
        return data


class ProgramForm(forms.ModelForm[Program]):
    class Meta:
        model = Program
        fields = ["name", "is_active"]


class AreaForm(forms.ModelForm[Area]):
    class Meta:
        model = Area
        fields = ["name", "boundary", "is_active"]


class ServiceTypeForm(forms.ModelForm[ServiceType]):
    class Meta:
        model = ServiceType
        fields = ["name", "position", "is_active"]


class PartnerForm(forms.ModelForm[Partner]):
    class Meta:
        model = Partner
        fields = ["name", "is_active"]


class OutcomeTypeForm(forms.ModelForm[OutcomeType]):
    class Meta:
        model = OutcomeType
        fields = ["name", "is_active"]


class ShiftForm(forms.Form):
    program = forms.ModelChoiceField(Program.objects.none(), empty_label=None)
    starts_at = forms.DateTimeField(
        label="Start",
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
    )

    def __init__(self, user: User, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.initial["starts_at"] = timezone.localtime().replace(second=0, microsecond=0)
        programs = self.fields["program"]
        assert isinstance(programs, forms.ModelChoiceField)  # noqa: S101
        programs.queryset = user.programs()

    def clean_starts_at(self) -> datetime:
        starts_at: datetime = self.cleaned_data["starts_at"]
        if abs(starts_at - timezone.now()) > timedelta(hours=24):
            raise forms.ValidationError("A shift starts within one day of now.")
        return starts_at


class UserForm(forms.ModelForm[User]):
    class Meta:
        model = User
        fields = ["username", "display_name", "office_role", "is_active"]


class MembershipFormSet(BaseInlineFormSet[Membership, User, forms.ModelForm[Membership]]):
    def clean(self) -> None:
        super().clean()
        kept = [form for form in self.forms if form.has_changed() or form.instance.pk]
        if self.instance.office_role and any(
            not getattr(form, "cleaned_data", {}).get("DELETE") for form in kept
        ):
            raise forms.ValidationError(
                "Someone with a role for the whole organisation cannot belong to a program."
            )


memberships_formset = inlineformset_factory(
    User, Membership, formset=MembershipFormSet, fields=["program", "role"], extra=1
)
