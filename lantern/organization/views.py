import pyotp
import segno
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.forms import SetPasswordForm
from django.db import connection
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from lantern.organization.access import StaffRequest
from lantern.organization.forms import CodeForm, SignInForm
from lantern.organization.middleware import FIELD_LIMIT, OFFICE_IDLE_SECONDS
from lantern.organization.models import AuditEntry, OfficeRole, Role, SignInFailure, User, code_step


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
        if not form.user.needs_second_factor:
            return _start_session(request, form.user, _next_page(request))
        # Not signed in yet. The session only remembers who proved the password, for 10 minutes.
        request.session.flush()
        request.session["waiting_code"] = {"user": form.user.pk, "next": _next_page(request)}
        request.session.set_expiry(600)
        return redirect("sign-in-code")
    return render(request, "organization/sign_in.html", {"form": form, "next": _next_page(request)})


@login_not_required
def sign_in_code(request: HttpRequest) -> HttpResponse:
    """Asks for the second factor, or sets it up the first time."""
    waiting = request.session.get("waiting_code")
    user = User.objects.filter(pk=waiting["user"], is_active=True).first() if waiting else None
    if not waiting or not user:
        return redirect("sign-in")

    form = CodeForm(request.POST or None)
    new_secret = ""
    if not user.second_factor:
        new_secret = request.session.setdefault("new_secret", pyotp.random_base32())

    if request.method == "POST" and form.is_valid():
        code = form.cleaned_data["code"]
        if SignInFailure.blocks(user.username):
            form.add_error(None, "Too many attempts. Try again in 15 minutes.")
        elif new_secret and code_step(new_secret, code) is not None:
            user.set_second_factor(new_secret)
            return _start_session(request, user, waiting["next"])
        elif not new_secret and user.accepts_code(code):
            return _start_session(request, user, waiting["next"])
        else:
            SignInFailure.register(user.username)
            form.add_error("code", "This code is not correct, or was already used.")

    context: dict[str, object] = {"form": form}
    if new_secret:
        address = pyotp.TOTP(new_secret).provisioning_uri(user.username, issuer_name="Lantern")
        context |= {"secret": new_secret, "qr_code": segno.make(address).svg_data_uri(scale=5)}
    return render(request, "organization/sign_in_code.html", context)


@require_POST
def sign_out(request: StaffRequest) -> HttpResponse:
    logout(request)
    return redirect("sign-in")


def change_password(request: StaffRequest) -> HttpResponse:
    form = SetPasswordForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        request.user.must_change_password = False
        form.save()
        update_session_auth_hash(request, request.user)
        messages.success(request, "Password changed.")
        return redirect("home")
    context = {"title": "Choose a new password", "form": form, "action": "Save password"}
    return render(request, "organization/form.html", context)


# The first page of each role. The order matters for people with more than one.
FIRST_PAGE = {
    OfficeRole.ADMINISTRATOR: "administration",
    OfficeRole.EXECUTIVE: "dashboard",
    Role.PROGRAM_MANAGER: "dashboard",
    Role.CASE_MANAGER: "my-day",
    Role.OUTREACH_WORKER: "shifts",
}


def home(request: StaffRequest) -> HttpResponse:
    for role, page in FIRST_PAGE.items():
        if role in request.user.roles:
            return redirect(page)
    return render(request, "organization/home.html")


def _next_page(request: HttpRequest) -> str:
    page = request.POST.get("next") or request.GET.get("next") or ""
    own = url_has_allowed_host_and_scheme(page, {request.get_host()}, request.is_secure())
    return page if own else "/"


def _start_session(request: HttpRequest, user: User, next_page: str) -> HttpResponse:
    SignInFailure.forget(user.username)
    login(request, user)
    AuditEntry.record(user, "signed in", user)
    for name in ("waiting_code", "new_secret"):
        request.session.pop(name, None)
    office = user.needs_second_factor
    request.session["office"] = office
    request.session.set_expiry(OFFICE_IDLE_SECONDS if office else timezone.now() + FIELD_LIMIT)
    return redirect(next_page)
