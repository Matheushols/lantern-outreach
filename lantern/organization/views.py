from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_not_required
from django.db import connection
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from lantern.organization.access import StaffRequest
from lantern.organization.forms import SignInForm
from lantern.organization.middleware import FIELD_LIMIT, OFFICE_IDLE_SECONDS
from lantern.organization.models import SignInFailure, User


@login_not_required
def health(request: HttpRequest) -> HttpResponse:
    """Tells Docker whether the application can reach its database."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return HttpResponse("ok", content_type="text/plain")


@login_not_required
def sign_in(request: HttpRequest) -> HttpResponse:
    form = SignInForm(request.POST or None)
    if request.method == "POST" and form.is_valid() and form.user:
        return _start_session(request, form.user, _next_page(request))
    return render(request, "organization/sign_in.html", {"form": form, "next": _next_page(request)})


@require_POST
def sign_out(request: StaffRequest) -> HttpResponse:
    logout(request)
    return redirect("sign-in")


def home(request: StaffRequest) -> HttpResponse:
    return render(request, "organization/home.html")


def _next_page(request: HttpRequest) -> str:
    page = request.POST.get("next") or request.GET.get("next") or ""
    own = url_has_allowed_host_and_scheme(page, {request.get_host()}, request.is_secure())
    return page if own else "/"


def _start_session(request: HttpRequest, user: User, next_page: str) -> HttpResponse:
    SignInFailure.forget(user.username)
    login(request, user)
    office = bool(user.office_role)
    request.session["office"] = office
    request.session.set_expiry(OFFICE_IDLE_SECONDS if office else timezone.now() + FIELD_LIMIT)
    return redirect(next_page)
