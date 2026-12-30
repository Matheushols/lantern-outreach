"""Which phones are in use, and how to stop one that was lost."""

from uuid import UUID

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.sessions.backends.db import SessionStore
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from lantern.organization.access import StaffRequest, allow
from lantern.organization.models import AuditEntry, Membership, Role, User
from lantern.outreach.models import Phone

COOKIE = "lantern_phone"
ONE_YEAR = 365 * 24 * 60 * 60


def people_supervised_by(user: User) -> set[int]:
    managed = user.programs(Role.PROGRAM_MANAGER)
    people = Membership.objects.filter(program__in=managed)
    return set(people.values_list("user_id", flat=True))


def asking_phone(request: HttpRequest) -> Phone | None:
    identifier = request.get_signed_cookie(COOKIE, default=None)
    return Phone.objects.filter(pk=UUID(identifier)).first() if identifier else None


def register(request: HttpRequest, user: User) -> Phone:
    """Finds the phone that is asking, or notes a new one. Blocking also ends its session."""
    phone = asking_phone(request) or Phone(user=user, kind=_kind(request))
    if phone.blocked_at:
        logout(request)
        return phone
    phone.user = user
    phone.session_key = request.session.session_key or ""
    phone.save()
    return phone


def remember(response: HttpResponse, phone: Phone) -> None:
    response.set_signed_cookie(
        COOKIE, str(phone.pk), max_age=ONE_YEAR, httponly=True, samesite="Lax", path="/api/"
    )


def _kind(request: HttpRequest) -> str:
    agent = request.headers.get("User-Agent", "")
    known = {"iPhone": "iPhone", "Android": "Android phone"}
    return next((name for mark, name in known.items() if mark in agent), "Computer")


@allow(Role.PROGRAM_MANAGER)
def phones(request: StaffRequest) -> HttpResponse:
    supervised = Phone.objects.filter(user__in=people_supervised_by(request.user))
    context = {"phones": supervised.select_related("user")}
    return render(request, "outreach/phones.html", context)


@allow(Role.PROGRAM_MANAGER)
@require_POST
def block_phone(request: StaffRequest, pk: UUID) -> HttpResponse:
    supervised = Phone.objects.filter(user__in=people_supervised_by(request.user))
    phone = get_object_or_404(supervised, pk=pk)
    block = request.POST.get("action") == "block"
    phone.blocked_at = timezone.now() if block else None
    phone.save(update_fields=["blocked_at"])
    if block:
        SessionStore(phone.session_key).delete()
    AuditEntry.record(request.user, "blocked" if block else "unblocked", phone)
    messages.success(request, f"{phone}: {'blocked' if block else 'in use again'}.")
    return redirect("phones")
