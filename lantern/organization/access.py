"""Who is asking, and what they may open."""

from django.http import HttpRequest

from lantern.organization.models import User


class StaffRequest(HttpRequest):
    """A request that passed the sign-in middleware."""

    user: User
