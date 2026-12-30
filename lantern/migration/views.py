from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from lantern.migration.checking import check, same_words
from lantern.migration.forms import ApproveForm, ColumnsForm, UploadForm, WordsForm
from lantern.migration.loading import NotLoaded, load, sign_off, undo
from lantern.migration.models import ImportBatch
from lantern.migration.planning import preview
from lantern.migration.reading import Unreadable, stage
from lantern.organization.access import StaffRequest, allow
from lantern.organization.models import AuditEntry, Role

only_program_managers = allow(Role.PROGRAM_MANAGER)
CHANGEABLE = {ImportBatch.Status.STAGED, ImportBatch.Status.CHECKED}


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
    rows = batch.rows.all()
    if "problems" in request.GET:
        rows = rows.exclude(problems=[])
    changeable = batch.status in CHANGEABLE
    context = {
        "batch": batch,
        "page": Paginator(rows, 50).get_page(request.GET.get("page")),
        "problems": batch.rows.exclude(problems=[]).count(),
        "columns_form": ColumnsForm(batch) if changeable else None,
        "preview": preview(batch) if batch.status == ImportBatch.Status.CHECKED else None,
        "approve_form": ApproveForm(),
        "words_form": WordsForm(batch) if changeable and batch.mapping else None,
    }
    return render(request, "migration/import.html", context)


@only_program_managers
@require_POST
def map_import(request: StaffRequest, pk: int) -> HttpResponse:
    """Saves the meaning of the columns or of the words, and checks every row again."""
    changeable = ImportBatch.managed_by(request.user).filter(status__in=CHANGEABLE)
    batch = get_object_or_404(changeable, pk=pk)
    if "date_format" in request.POST:
        columns = ColumnsForm(batch, request.POST)
        if not columns.is_valid():
            messages.error(
                request, " ".join(map(str, columns.non_field_errors())) or "Choose the columns."
            )
            return redirect("import", pk)
        batch.mapping = columns.mapping()
        batch.mapping["words"] = same_words(batch)
    elif batch.mapping:
        words = WordsForm(batch, request.POST)
        if words.is_valid():
            batch.mapping["words"] = words.words()
    else:
        return redirect("import", pk)
    batch.save(update_fields=["mapping"])
    check(batch)
    return redirect("import", pk)


@only_program_managers
@require_POST
def approve_import(request: StaffRequest, pk: int) -> HttpResponse:
    batch = get_object_or_404(ImportBatch.managed_by(request.user), pk=pk)
    form = ApproveForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Write how many rows the spreadsheet has.")
        return redirect("import", pk)
    data = form.cleaned_data
    try:
        load(batch, data["rows"], request.user, leave_out_problems=data["leave_out"])
        messages.success(request, "Loaded. Compare the reports before you sign off.")
    except NotLoaded as problem:
        messages.error(request, str(problem))
    return redirect("import", pk)


@only_program_managers
@require_POST
def sign_import(request: StaffRequest, pk: int) -> HttpResponse:
    batch = get_object_or_404(ImportBatch.managed_by(request.user), pk=pk)
    try:
        sign_off(batch, request.user)
        messages.success(request, "Signed off. The copy of the spreadsheet was deleted.")
    except NotLoaded as problem:
        messages.error(request, str(problem))
    return redirect("import", pk)


@only_program_managers
@require_POST
def undo_import(request: StaffRequest, pk: int) -> HttpResponse:
    batch = get_object_or_404(ImportBatch.managed_by(request.user), pk=pk)
    try:
        undo(batch, request.user)
        messages.success(request, "Undone. Everything this file created was removed.")
    except NotLoaded as problem:
        messages.error(request, str(problem))
    return redirect("import", pk)
