from dataclasses import replace
from urllib.parse import urlencode

from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from lantern.organization.access import StaffRequest, allow
from lantern.organization.models import AuditEntry, OfficeRole, Role
from lantern.reporting.choices import Dimension, MeasureKind
from lantern.reporting.exports import lines, to_csv, to_excel
from lantern.reporting.forms import (
    FilterForm,
    FreezeForm,
    MeasureForm,
    ReportForm,
    SaveReportForm,
    TargetForm,
)
from lantern.reporting.freezing import compare, freeze, programs_of, readable_by
from lantern.reporting.measures import Scope
from lantern.reporting.models import ContractTarget, Measure, SavedReport
from lantern.reporting.progress import progress
from lantern.reporting.tables import needs_protection, table_for

only_program_managers = allow(Role.PROGRAM_MANAGER)
only_managers = allow(Role.CASE_MANAGER, Role.PROGRAM_MANAGER)
anyone_with_reports = allow(*Role.values, OfficeRole.EXECUTIVE)


@anyone_with_reports
def dashboard(request: StaffRequest) -> HttpResponse:
    form = FilterForm(request.user, request.GET)
    context: dict[str, object] = {"form": form}
    if form.is_valid():
        today = timezone.localdate()
        protected = needs_protection(request.user)
        running = ContractTarget.objects.filter(
            program__in=form.scope.programs, starts_on__lte=today, ends_on__gte=today
        ).select_related("program", "measure")
        if form.cleaned_data["program"]:
            running = running.filter(program=form.cleaned_data["program"])
        context |= {
            "first": form.cleaned_data["first"],
            "last": form.cleaned_data["last"],
            "headlines": [
                table_for(form.question(kind), protected=protected) for kind in MeasureKind
            ],
            "tables": [
                table_for(
                    form.question(MeasureKind.ENCOUNTERS, Dimension.AREA), protected=protected
                ),
                table_for(
                    form.question(MeasureKind.SERVICES, Dimension.SERVICE), protected=protected
                ),
            ],
            "rows": [progress(target, protected=protected) for target in running],
        }
    part = "HX-Request" in request.headers
    template = "reporting/figures.html" if part else "reporting/dashboard.html"
    return render(request, template, context)


@only_managers
def targets(request: StaffRequest) -> HttpResponse:
    programs = request.user.programs(Role.CASE_MANAGER, Role.PROGRAM_MANAGER)
    found = ContractTarget.objects.filter(program__in=programs).select_related("program", "measure")
    context = {
        "rows": [progress(target, protected=False) for target in found],
        "measures": Measure.objects.all(),
    }
    return render(request, "reporting/targets.html", context)


@only_program_managers
def target_details(request: StaffRequest, pk: int | None = None) -> HttpResponse:
    managed = ContractTarget.objects.filter(program__in=request.user.programs(Role.PROGRAM_MANAGER))
    target = get_object_or_404(managed, pk=pk) if pk else None
    form = TargetForm(request.user, request.POST or None, instance=target)
    if request.method == "POST" and form.is_valid():
        AuditEntry.record(request.user, "changed" if pk else "created", form.save())
        messages.success(request, "Saved.")
        return redirect("targets")
    title = "Change target" if pk else "New target"
    return render(request, "organization/form.html", {"title": title, "form": form})


@only_program_managers
def new_measure(request: StaffRequest) -> HttpResponse:
    """Measures are not changed later: past targets were agreed with that definition."""
    form = MeasureForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        AuditEntry.record(request.user, "created", form.save())
        messages.success(request, "Saved.")
        return redirect("targets")
    return render(request, "organization/form.html", {"title": "New measure", "form": form})


@anyone_with_reports
def reports(request: StaffRequest) -> HttpResponse:
    form = ReportForm(request.user, request.GET or None)
    context: dict[str, object] = {"form": form, "saved": SavedReport.readable_by(request.user)}
    if form.is_valid():
        protected = needs_protection(request.user)
        context |= {
            "table": table_for(form.report_question(), protected=protected),
            "definition": urlencode(form.definition()),
            "save_form": SaveReportForm(),
            "freeze_form": FreezeForm(),
        }
    return render(request, "reporting/reports.html", context)


@anyone_with_reports
@require_POST
def save_report(request: StaffRequest) -> HttpResponse:
    """The definition comes in the address, as in the page that showed the report."""
    form = ReportForm(request.user, request.GET)
    naming = SaveReportForm(request.POST)
    if form.is_valid() and naming.is_valid():
        naming.instance.owner = request.user
        naming.instance.definition = form.definition()
        AuditEntry.record(request.user, "created", naming.save())
        messages.success(request, "Saved.")
    else:
        messages.error(request, "Not saved. A report needs a name.")
    return redirect(f"{reverse('reports')}?{request.GET.urlencode()}")


@anyone_with_reports
def saved_report(request: StaffRequest, pk: int) -> HttpResponse:
    report = get_object_or_404(SavedReport.readable_by(request.user), pk=pk)
    if request.method == "POST":
        if report.owner == request.user:
            AuditEntry.record(request.user, "deleted", report)
            report.delete()
            messages.success(request, "Deleted.")
        return redirect("reports")
    return redirect(f"{reverse('reports')}?{urlencode(report.definition)}")


@anyone_with_reports
def export_report(request: StaffRequest) -> HttpResponse:
    """The numbers of the page, in a file. A copy for third parties hides small groups (R17)."""
    form = ReportForm(request.user, request.GET)
    if not form.is_valid():
        messages.error(request, "Choose the report first.")
        return redirect("reports")
    protected = needs_protection(request.user) or "internal" not in request.GET
    rows = lines(table_for(form.report_question(), protected=protected), request.user)
    excel = request.GET.get("format") == "xlsx"
    AuditEntry.record(
        request.user,
        f"exported a report ({'protected' if protected else 'internal'}),",
        request.user,
    )
    sheet = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    name = f"lantern-{timezone.localdate()}.{'xlsx' if excel else 'csv'}"
    return HttpResponse(
        to_excel(rows) if excel else to_csv(rows),
        content_type=sheet if excel else "text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@only_program_managers
@require_POST
def freeze_report(request: StaffRequest) -> HttpResponse:
    form = ReportForm(request.user, request.GET)
    naming = FreezeForm(request.POST)
    if not form.is_valid() or not naming.is_valid():
        messages.error(request, "Not frozen. Write a title and who receives it.")
        return redirect(f"{reverse('reports')}?{request.GET.urlencode()}")
    question = form.report_question()
    managed = request.user.programs(Role.PROGRAM_MANAGER).values_list("pk", flat=True)
    if question.program is None:
        # Fixed now, so that a program joined later does not change what was sent.
        question = replace(question, scope=Scope(frozenset(managed)))
    if not programs_of(question) <= set(managed):
        messages.error(request, "You can only freeze reports of programs that you manage.")
        return redirect("frozen-reports")
    data = naming.cleaned_data
    report = freeze(question, data["title"], data["sent_to"], request.user)
    AuditEntry.record(request.user, "froze", report)
    messages.success(request, "Frozen. These figures will not change.")
    return redirect("frozen-report", report.pk)


@only_program_managers
def frozen_reports(request: StaffRequest) -> HttpResponse:
    context = {"found": readable_by(request.user)}
    return render(request, "reporting/frozen_reports.html", context)


@only_program_managers
def frozen_report(request: StaffRequest, pk: int) -> HttpResponse:
    report = next((found for found in readable_by(request.user) if found.pk == pk), None)
    if not report:
        raise Http404
    context = {"report": report, "comparison": compare(report)}
    return render(request, "reporting/frozen_report.html", context)
