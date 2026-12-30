from django.contrib import messages
from django.db import transaction
from django.db.models import QuerySet
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from lantern.clients.duplicates import find_duplicates, merge, undo_merge
from lantern.clients.models import (
    Client,
    ClientMerge,
    ClientStatus,
    DuplicatePair,
    comparable_clients,
)
from lantern.clients.profiles import NotAllowed
from lantern.organization.access import StaffRequest, allow
from lantern.organization.models import AuditEntry, Role, User

Decision = DuplicatePair.Decision
only_program_managers = allow(Role.PROGRAM_MANAGER)


def pairs_for(user: User) -> QuerySet[DuplicatePair]:
    """Pairs waiting for a decision, when the user may see both people."""
    people = comparable_clients(user).values("pk")
    waiting = DuplicatePair.objects.filter(decision=Decision.WAITING)
    return waiting.filter(first__in=people, second__in=people).select_related("first", "second")


@only_program_managers
def duplicates(request: StaffRequest) -> HttpResponse:
    return render(request, "clients/duplicates.html", {"pairs": pairs_for(request.user)})


@only_program_managers
@require_POST
def look_for_duplicates(request: StaffRequest) -> HttpResponse:
    find_duplicates()
    messages.success(request, "The list is up to date.")
    return redirect("duplicates")


@only_program_managers
def compare(request: StaffRequest, pk: int) -> HttpResponse:
    pair = get_object_or_404(pairs_for(request.user), pk=pk)
    if request.method == "POST" and request.POST.get("decision") == Decision.DIFFERENT:
        pair.decide(Decision.DIFFERENT, request.user)
        AuditEntry.record(request.user, "kept apart", pair)
        messages.success(request, "Noted: they are different people. The pair will not return.")
        return redirect("duplicates")
    if request.method == "POST" and request.POST.get("keep") in {"first", "second"}:
        keep_first = request.POST["keep"] == "first"
        kept, merged = (pair.first, pair.second) if keep_first else (pair.second, pair.first)
        try:
            with transaction.atomic():
                merge(merged, kept, request.user)
                pair.decide(Decision.SAME, request.user)
        except NotAllowed as problem:
            messages.error(request, str(problem))
            return redirect("compare", pk)
        messages.success(request, "Merged. It can be undone from the profile.")
        return _profile(kept)
    for client in (pair.first, pair.second):
        AuditEntry.record(request.user, "opened", client)
    return render(request, "clients/compare.html", {"pair": pair})


@only_program_managers
@require_POST
def separate(request: StaffRequest, pk: int, merge_pk: int) -> HttpResponse:
    client = get_object_or_404(comparable_clients(request.user), pk=pk)
    merges = ClientMerge.objects.filter(merged__in=client.family(), undone_at=None)
    undo_merge(get_object_or_404(merges, pk=merge_pk), request.user)
    messages.success(request, "The profiles are separate again.")
    return _profile(client)


def _profile(client: Client) -> HttpResponse:
    active = client.status == ClientStatus.ACTIVE
    return redirect("client" if active else "client-without-consent", client.pk)
