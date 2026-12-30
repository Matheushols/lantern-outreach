from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from lantern.clients.forms import ConsentForm, NewProfileForm, ProfileForm, ShareForm
from lantern.clients.models import Client, managed_clients
from lantern.clients.profiles import NotAllowed, create_profile, share
from lantern.organization.access import StaffRequest, allow
from lantern.organization.models import AuditEntry, Role

only_program_staff = allow(*Role.values)
only_managers = allow(Role.CASE_MANAGER, Role.PROGRAM_MANAGER)


@only_program_staff
def clients(request: StaffRequest) -> HttpResponse:
    """The name travels in the body of the request, so that it never reaches a log (A05)."""
    name = request.POST.get("name", "").strip()[:100]
    visible = Client.objects.visible_to(request.user)
    context = {"name": name, "found": visible.named(name)[:20] if name else visible[:50]}
    part = "HX-Request" in request.headers
    return render(request, "clients/found.html" if part else "clients/clients.html", context)


@only_program_staff
def client_details(request: StaffRequest, pk: int) -> HttpResponse:
    """Outreach workers see the name and the basic needs, and managers the whole profile."""
    client = get_object_or_404(Client.objects.visible_to(request.user), pk=pk)
    AuditEntry.record(request.user, "opened", client)
    if not managed_clients(request.user).filter(pk=pk).exists():
        return render(request, "clients/client_basic.html", {"client": client})
    context = {
        "client": client,
        "consents": client.consents.select_related("recorded_by"),
        "share_form": ShareForm(client),
    }
    return render(request, "clients/client.html", context)


@only_managers
def change_client(request: StaffRequest, pk: int) -> HttpResponse:
    client = get_object_or_404(managed_clients(request.user), pk=pk)
    form = ProfileForm(request.POST or None, instance=client)
    if request.method == "POST" and form.is_valid():
        AuditEntry.record(request.user, "changed", form.save())
        return redirect("client", pk)
    return render(request, "organization/form.html", {"title": "Change profile", "form": form})


@only_managers
@require_POST
def share_client(request: StaffRequest, pk: int) -> HttpResponse:
    client = get_object_or_404(managed_clients(request.user), pk=pk)
    form = ShareForm(client, request.POST)
    if form.is_valid():
        try:
            share(client, form.cleaned_data["program"], request.user)
            messages.success(request, "Shared.")
        except NotAllowed as problem:
            messages.error(request, str(problem))
    return redirect("client", pk)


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
        return redirect("client", client.pk)
    return render(request, "clients/new_client.html", {"consent": consent, "profile": profile})
