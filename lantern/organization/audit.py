from django import forms
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import render

from lantern.organization.access import StaffRequest, allow
from lantern.organization.models import AuditEntry, OfficeRole, Role, User


class AuditFilter(forms.Form):
    person = forms.ModelChoiceField(User.objects.none(), required=False, empty_label="Everyone")
    day = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))


@allow(Role.PROGRAM_MANAGER)
def access_log(request: StaffRequest) -> HttpResponse:
    """What the staff of the manager's programs did, and what administrators changed."""
    programs = request.user.programs(Role.PROGRAM_MANAGER)
    people = User.objects.filter(
        Q(memberships__program__in=programs) | Q(office_role=OfficeRole.ADMINISTRATOR)
    ).distinct()
    entries = AuditEntry.objects.filter(user_id__in=people.values("pk"))

    form = AuditFilter(request.GET)
    form.fields["person"].queryset = people  # type: ignore[attr-defined]
    if form.is_valid():
        if form.cleaned_data["person"]:
            entries = entries.filter(user_id=form.cleaned_data["person"].pk)
        if form.cleaned_data["day"]:
            entries = entries.filter(occurred_at__date=form.cleaned_data["day"])

    page = Paginator(entries, 50).get_page(request.GET.get("page"))
    names = dict(people.values_list("pk", "display_name"))
    rows = [(entry, names.get(entry.user_id or 0, "")) for entry in page]
    context = {"form": form, "page": page, "rows": rows}
    return render(request, "organization/access_log.html", context)
