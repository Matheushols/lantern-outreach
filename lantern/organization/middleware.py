from collections.abc import Callable
from datetime import timedelta

from django.contrib.auth import logout
from django.http import HttpRequest, HttpResponse

from lantern.organization.models import User

OFFICE_IDLE_SECONDS = 30 * 60  # a number is renewed when the session is saved, a date is not
FIELD_LIMIT = timedelta(hours=14)


class SessionPolicy:
    """Ends office sessions after 30 idle minutes.

    Field sessions last for the shift: signing in gives them a fixed end, so they are not renewed.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if request.session.get("office"):
            request.session.modified = True  # saving it again starts the 30 minutes again
        elif isinstance(request.user, User) and request.user.needs_second_factor:
            logout(request)  # received an office role after signing in with a password only
        return self.get_response(request)
