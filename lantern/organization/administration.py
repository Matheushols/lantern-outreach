"""Lists that the organisation maintains by itself."""

import secrets
from dataclasses import dataclass
from typing import Any

from django import forms
from django.contrib import messages
from django.db import models, transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from lantern.organization.access import StaffRequest, allow
from lantern.organization.forms import (
    AreaForm,
    OutcomeTypeForm,
    PartnerForm,
    ProgramForm,
    ServiceTypeForm,
    UserForm,
    memberships_formset,
)
from lantern.organization.models import (
    Area,
    AuditEntry,
    OfficeRole,
    OutcomeType,
    Partner,
    Program,
    ServiceType,
    User,
)

only_administrators = allow(OfficeRole.ADMINISTRATOR)


@dataclass(frozen=True)
class Listing:
    title: str
    one: str
    model: type[models.Model]
    form: type[forms.ModelForm[Any]]


LISTINGS = {
    "programs": Listing("Programs", "program", Program, ProgramForm),
    "areas": Listing("Areas", "area", Area, AreaForm),
    "services": Listing("Types of service", "type of service", ServiceType, ServiceTypeForm),
    "partners": Listing("Partner organisations", "partner", Partner, PartnerForm),
    "outcomes": Listing("Outcomes of cases", "outcome", OutcomeType, OutcomeTypeForm),
}


@only_administrators
def administration(request: StaffRequest) -> HttpResponse:
    return render(request, "organization/administration.html", {"listings": LISTINGS})


@only_administrators
def listing(request: StaffRequest, kind: str) -> HttpResponse:
    found = _listing(kind)
    context = {"listing": found, "kind": kind, "items": found.model._default_manager.all()}
    return render(request, "organization/listing.html", context)


@only_administrators
def listing_item(request: StaffRequest, kind: str, pk: int | None = None) -> HttpResponse:
    found = _listing(kind)
    item = get_object_or_404(found.model, pk=pk) if pk else None
    form = found.form(request.POST or None, instance=item)
    if request.method == "POST" and form.is_valid():
        AuditEntry.record(request.user, "changed" if pk else "created", form.save())
        messages.success(request, "Saved.")
        return redirect("listing", kind)
    title = f"Change {found.one}" if item else f"Add {found.one}"
    return render(request, "organization/form.html", {"title": title, "form": form})


def _listing(kind: str) -> Listing:
    if kind not in LISTINGS:
        raise Http404
    return LISTINGS[kind]


@only_administrators
def users(request: StaffRequest) -> HttpResponse:
    people = User.objects.prefetch_related("memberships__program")
    return render(request, "organization/users.html", {"people": people})


@only_administrators
@transaction.atomic
def user_details(request: StaffRequest, pk: int | None = None) -> HttpResponse:
    person = get_object_or_404(User, pk=pk) if pk else User()
    form = UserForm(request.POST or None, instance=person)
    memberships = memberships_formset(request.POST or None, instance=person)
    # The first form fills the person, whose role the second one checks.
    if request.method == "POST" and all([form.is_valid(), memberships.is_valid()]):
        form.save()
        memberships.save()
        AuditEntry.record(request.user, "changed" if pk else "created", person)
        if not pk:
            return _give_temporary_password(request, person)
        messages.success(request, "Saved.")
        return redirect("users")
    context = {"form": form, "memberships": memberships, "person": person}
    return render(request, "organization/user.html", context)


@only_administrators
@require_POST
def reset_password(request: StaffRequest, pk: int) -> HttpResponse:
    return _give_temporary_password(request, get_object_or_404(User, pk=pk))


@only_administrators
@require_POST
def reset_second_factor(request: StaffRequest, pk: int) -> HttpResponse:
    person = get_object_or_404(User, pk=pk)
    person.set_second_factor("")
    AuditEntry.record(request.user, "reset the second factor", person)
    messages.success(request, f"{person} will set up the authenticator app at the next sign-in.")
    return redirect("user", pk)


def _give_temporary_password(request: StaffRequest, person: User) -> HttpResponse:
    password = secrets.token_urlsafe(12)
    person.set_password(password)
    person.must_change_password = True
    person.save()
    AuditEntry.record(request.user, "gave a temporary password", person)
    context = {"person": person, "password": password}
    response = render(request, "organization/temporary_password.html", context)
    response.headers["Cache-Control"] = "no-store"
    return response
