"""What the field app asks from the server."""

from django.contrib.auth.decorators import login_not_required
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from lantern.organization.models import Area, Partner, ServiceType, Shift, User


@login_not_required
@require_GET
def field_app(request: HttpRequest) -> HttpResponse:
    return render(request, "outreach/field.html")


@login_not_required
@require_GET
@ensure_csrf_cookie
def field_data(request: HttpRequest) -> HttpResponse:
    """The lists the phone keeps for the shift. Nothing about clients leaves the server."""
    user = request.user
    if not isinstance(user, User):
        return JsonResponse({"error": "signed out"}, status=401)
    shifts = Shift.objects.open().filter(workers=user, program__in=user.programs())
    return JsonResponse(
        {
            "user": {"id": user.pk, "name": user.display_name},
            "shifts": [
                {"id": shift.pk, "name": str(shift), "startsAt": shift.starts_at}
                for shift in shifts.select_related("program")
            ],
            "areas": list(Area.objects.filter(is_active=True).values("id", "name", "boundary")),
            "services": list(ServiceType.objects.filter(is_active=True).values("id", "name")),
            "partners": list(Partner.objects.filter(is_active=True).values("id", "name")),
        },
        headers={"Cache-Control": "no-store"},
    )
