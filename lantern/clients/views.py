from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect, render

from lantern.clients.forms import ConsentForm, NewProfileForm
from lantern.clients.profiles import create_profile
from lantern.organization.access import StaffRequest, allow
from lantern.organization.models import Role

only_managers = allow(Role.CASE_MANAGER, Role.PROGRAM_MANAGER)


@only_managers
def new_client(request: StaffRequest) -> HttpResponse:
    consent = ConsentForm(request.POST or None)
    profile = NewProfileForm(request.user, request.POST or None)
    if request.method == "POST" and all([consent.is_valid(), profile.is_valid()]):
        client = create_profile(
            profile.save(commit=False),
            program=profile.cleaned_data["program"],
            scopes=consent.scopes(),
            method=consent.cleaned_data["method"],
            author=request.user,
        )
        messages.success(request, f"{client} has a profile now.")
        return redirect("home")
    return render(request, "clients/new_client.html", {"consent": consent, "profile": profile})
