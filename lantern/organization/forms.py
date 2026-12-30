from typing import Any

from django import forms
from django.contrib.auth import authenticate

from lantern.organization.models import SignInFailure, User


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
