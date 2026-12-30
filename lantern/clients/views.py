from uuid import UUID

from django.contrib import messages
from django.db.models import QuerySet
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from lantern.clients.forms import (
    ConsentForm,
    EraseForm,
    FindEncountersForm,
    NewProfileForm,
    ProfileForm,
    ShareForm,
)
from lantern.clients.links import link, settle_hint, undo_link
from lantern.clients.models import (
    Client,
    ClientMerge,
    ConsentScope,
    EncounterLink,
    LinkOrigin,
    managed_clients,
)
from lantern.clients.profiles import (
    NotAllowed,
    consent_again,
    create_profile,
    erase,
    share,
    withdraw,
)
from lantern.organization.access import StaffRequest, allow
from lantern.organization.models import AuditEntry, Role, User
from lantern.outreach.models import Encounter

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
        "merges": active_merges(client),
        "links": links_seen_by(request.user, client),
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


def active_merges(client: Client) -> QuerySet[ClientMerge]:
    merges = ClientMerge.objects.filter(merged__in=client.family(), undone_at=None)
    return merges.select_related("merged")


def links_seen_by(user: User, client: Client) -> QuerySet[EncounterLink]:
    """A profile may be shared between programs. The encounters of each one are not."""
    visible = Encounter.objects.visible_to(user)
    links = EncounterLink.objects.filter(client__in=client.family(), encounter__in=visible)
    return links.select_related(
        "encounter__area", "encounter__shift__program", "linked_by", "undone_by"
    )


@only_managers
def find_encounters(request: StaffRequest, pk: int) -> HttpResponse:
    client = get_object_or_404(managed_clients(request.user), pk=pk)
    form = FindEncountersForm(request.GET or None)
    found = None
    if form.is_valid():
        day = form.cleaned_data["day"]
        taken = EncounterLink.objects.filter(undone_at=None)
        found = (
            Encounter.objects.visible_to(request.user)
            .between(day, day)
            .filter(area=form.cleaned_data["area"], client_hint="")
            .exclude(pk__in=taken.values("encounter"))
            .prefetch_related("services__type")
        )
    context = {"client": client, "form": form, "found": found}
    return render(request, "clients/find_encounters.html", context)


@only_managers
@require_POST
def link_encounter(request: StaffRequest, pk: int, encounter: UUID) -> HttpResponse:
    client = get_object_or_404(managed_clients(request.user), pk=pk)
    chosen = get_object_or_404(Encounter.objects.visible_to(request.user), pk=encounter)
    try:
        link(chosen, client, LinkOrigin.RECOGNISED, request.user)
        messages.success(request, "Linked.")
    except NotAllowed as problem:
        messages.error(request, str(problem))
    return redirect("client", pk)


@only_managers
@require_POST
def undo_encounter_link(request: StaffRequest, pk: int, link_pk: int) -> HttpResponse:
    client = get_object_or_404(managed_clients(request.user), pk=pk)
    undo_link(get_object_or_404(links_seen_by(request.user, client), pk=link_pk), request.user)
    messages.success(request, "The link was undone. The encounter is anonymous again.")
    return redirect("client", pk)


@only_managers
def named_encounters(request: StaffRequest) -> HttpResponse:
    """People that workers named on the phone, waiting for someone to confirm who they are."""
    managed = request.user.programs(Role.CASE_MANAGER, Role.PROGRAM_MANAGER)
    waiting = Encounter.objects.filter(shift__program__in=managed).exclude(client_hint="")
    if request.method == "POST":
        encounter = get_object_or_404(waiting, pk=request.POST.get("encounter"))
        chosen = request.POST.get("client")
        client = get_object_or_404(managed_clients(request.user), pk=chosen) if chosen else None
        try:
            settle_hint(encounter, client, request.user)
            messages.success(request, "Confirmed." if client else "The encounter stays anonymous.")
        except NotAllowed as problem:
            messages.error(request, str(problem))
        return redirect("named-encounters")

    page = waiting.select_related("area", "recorded_by", "shift").order_by("-recorded_at")[:20]
    people = managed_clients(request.user)
    rows = [(encounter, people.named(encounter.client_hint)[:5]) for encounter in page]
    context = {"rows": rows, "total": waiting.count()}
    return render(request, "clients/named_encounters.html", context)


@only_managers
@require_POST
def withdraw_consent(request: StaffRequest, pk: int) -> HttpResponse:
    client = get_object_or_404(managed_clients(request.user), pk=pk)
    sharing = request.POST.get("scope") == ConsentScope.SHARING
    withdraw(client, ConsentScope.SHARING if sharing else ConsentScope.PROFILE, request.user)
    if sharing:
        messages.success(request, "The profile is no longer shown to other programs.")
        return redirect("client", pk)
    messages.success(request, "The consent was withdrawn. The profile left daily use.")
    return redirect("clients")


@allow(Role.PROGRAM_MANAGER)
def clients_without_consent(request: StaffRequest) -> HttpResponse:
    context = {"found": Client.objects.without_consent(request.user)}
    return render(request, "clients/without_consent.html", context)


@allow(Role.PROGRAM_MANAGER)
def client_without_consent(request: StaffRequest, pk: int) -> HttpResponse:
    client = get_object_or_404(Client.objects.without_consent(request.user), pk=pk)
    erasing = "confirmation" in request.POST
    consent = ConsentForm(None if erasing else request.POST or None)
    erasure = EraseForm(request.POST if erasing else None)
    if erasing and erasure.is_valid():
        erase(client, request.user)
        messages.success(request, "The profile was erased.")
        return redirect("clients-without-consent")
    if not erasing and request.method == "POST" and consent.is_valid():
        consent_again(client, consent.scopes(), consent.cleaned_data["method"], request.user)
        messages.success(request, "The profile is in use again.")
        return redirect("client", pk)
    AuditEntry.record(request.user, "opened", client)
    context = {
        "client": client,
        "consent": consent,
        "erasure": erasure,
        "merges": active_merges(client),
    }
    return render(request, "clients/client_without_consent.html", context)
