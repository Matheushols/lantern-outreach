from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from lantern.migration.forms import UploadForm
from lantern.migration.models import ImportBatch
from lantern.migration.reading import Unreadable, stage
from lantern.organization.access import StaffRequest, allow
from lantern.organization.models import AuditEntry, Role

only_program_managers = allow(Role.PROGRAM_MANAGER)


@only_program_managers
def imports(request: StaffRequest) -> HttpResponse:
    form = UploadForm(request.user, request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        file = form.cleaned_data["file"]
        try:
            batch = stage(file.read(), file.name, form.cleaned_data["program"], request.user)
        except Unreadable as problem:
            form.add_error("file", str(problem))
        else:
            AuditEntry.record(request.user, "uploaded", batch)
            return redirect("import", batch.pk)
    batches = ImportBatch.managed_by(request.user).select_related("program", "created_by")
    return render(request, "migration/imports.html", {"form": form, "batches": batches})


@only_program_managers
def import_details(request: StaffRequest, pk: int) -> HttpResponse:
    batch = get_object_or_404(ImportBatch.managed_by(request.user), pk=pk)
    AuditEntry.record(request.user, "opened", batch)
    context = {
        "batch": batch,
        "page": Paginator(batch.rows.all(), 50).get_page(request.GET.get("page")),
    }
    return render(request, "migration/import.html", context)
