from collections.abc import Callable
from datetime import timedelta

from django.contrib.auth import logout
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse

from lantern.organization.models import User

OFFICE_IDLE_SECONDS = 30 * 60  # a number is renewed when the session is saved, a date is not
FIELD_LIMIT = timedelta(hours=14)


class SessionPolicy:
    """Asks for a new password after a temporary one, and ends idle office sessions.

    Office sessions end after 30 minutes without activity.
    Field sessions last for the shift: signing in gives them a fixed end, so they are not renewed.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if request.session.get("office"):
            request.session.modified = True  # saving it again starts the 30 minutes again
        elif isinstance(request.user, User) and request.user.needs_second_factor:
            logout(request)  # received an office role after signing in with a password only
        if isinstance(request.user, User) and request.user.must_change_password:
            allowed = {reverse("change-password"), reverse("sign-out")}
            if request.path not in allowed:
                return redirect("change-password")
        response = self.get_response(request)
        if request.user.is_authenticated and "Cache-Control" not in response.headers:
            # Computers are shared: the "back" button must not show the pages of someone else.
            response.headers["Cache-Control"] = "no-store"
        return response
