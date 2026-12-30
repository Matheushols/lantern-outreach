"""What the field app asks from the server."""

import hashlib
import json
from pathlib import Path

from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.contrib.staticfiles import finders
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.template.loader import render_to_string
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from lantern.organization.models import Area, Partner, ServiceType, Shift, User
from lantern.outreach.phones import register, remember
from lantern.outreach.sealing import public_key


@login_not_required
@require_GET
def field_app(request: HttpRequest) -> HttpResponse:
    return render(request, "outreach/field.html")


APP_FILES = [
    "field/app.js",
    "field/app.css",
    "field/manifest.webmanifest",
    "field/icon-192.png",
    "organization/icon.svg",
    "vendor/nunito.woff2",
]


@login_not_required
@require_GET
def service_worker(request: HttpRequest) -> HttpResponse:
    """The service worker, told which files to keep. It changes whenever one of them does."""
    script = _built_file("field/service-worker.js").decode()
    contents = [script.encode(), render_to_string("outreach/field.html").encode()]
    contents += [_built_file(name) for name in APP_FILES]
    app = {
        "version": hashlib.sha256(b"".join(contents)).hexdigest()[:16],
        "page": reverse("field"),
        "files": [static(name) for name in APP_FILES],
    }
    return HttpResponse(
        f"self.LANTERN = {json.dumps(app)};\n{script}",
        content_type="text/javascript",
        headers={"Cache-Control": "no-cache"},
    )


def _built_file(name: str) -> bytes:
    path = Path(settings.STATIC_ROOT, name)
    found = str(path) if path.exists() else finders.find(name)
    if not found:
        raise Http404("The field app was not built")
    return Path(found).read_bytes()


@login_not_required
@require_GET
@ensure_csrf_cookie
def field_data(request: HttpRequest) -> HttpResponse:
    """The lists the phone keeps for the shift. Nothing about clients leaves the server."""
    user = request.user
    if not isinstance(user, User):
        return JsonResponse({"error": "signed out"}, status=401)
    phone = register(request, user)
    if phone.blocked_at:
        return JsonResponse({"error": "blocked"}, status=403)
    shifts = Shift.objects.open().filter(workers=user, program__in=user.programs())
    response = JsonResponse(
        {
            "user": {"id": user.pk, "name": user.display_name},
            "shifts": [
                {"id": shift.pk, "name": str(shift), "startsAt": shift.starts_at}
                for shift in shifts.select_related("program")
            ],
            "areas": list(Area.objects.filter(is_active=True).values("id", "name", "boundary")),
            "services": list(ServiceType.objects.filter(is_active=True).values("id", "name")),
            "partners": list(Partner.objects.filter(is_active=True).values("id", "name")),
            "sealingKey": public_key(),
        },
        headers={"Cache-Control": "no-store"},
    )
    remember(response, phone)
    return response
