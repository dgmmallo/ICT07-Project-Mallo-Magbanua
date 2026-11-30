"""Student pages and JSON endpoints. All paths here are under /student/ or /api/student/,
which the RBAC middleware already restricts to STUDENT; @role_required is the second layer."""
import csv
import json
from datetime import datetime, time, timedelta

from django.db import IntegrityError, transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from . import audit
from .decorators import role_required
from .forms import DailyLogEditForm, DailyLogForm, ReportFileForm, WeeklyReportForm
from .models import AuditLog, DailyLog, Placement, ReviewStatus, TimeEntry, User, WeeklyReport

student_only = role_required(User.Role.STUDENT)


# ------------------------------------------------------------------ helpers
def _placement(request):
    return Placement.objects.select_related("company").filter(student=request.user).first()


def _no_placement():
    return JsonResponse({"error": "No OJT placement is assigned to you yet. Please contact your advisor."}, status=400)


def _json_body(request):
    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _form_errors(form):
    return {f: [e["message"] for e in errs] for f, errs in form.errors.get_json_data().items()}


def _summary(placement):
    open_entry = placement.time_entries.filter(clock_out__isnull=True).first()
    return {
        "rendered_hours": placement.rendered_hours,
        "required_hours": placement.required_hours,
        "progress_percent": placement.progress_percent,
        "open_entry": {"id": open_entry.id, "clock_in": open_entry.clock_in.isoformat()} if open_entry else None,
        "revisions": {
            "logs": placement.logs.filter(status=ReviewStatus.REVISION).count(),
            "reports": placement.weekly_reports.filter(status=ReviewStatus.REVISION).count(),
        },
    }


def _log_json(log):
    return {
        "id": log.id, "log_date": log.log_date.isoformat(), "activities": log.activities,
        "learnings": log.learnings, "status": log.status, "status_display": log.get_status_display(),
        "advisor_comment": log.advisor_comment,
    }


def _report_json(report):
    return {
        "id": report.id, "week_start": report.week_start.isoformat(), "status": report.status,
        "status_display": report.get_status_display(), "uploaded_at": report.uploaded_at.isoformat(),
        "advisor_comment": report.advisor_comment,
    }


# ------------------------------------------------------------------ pages
@student_only
@require_GET
def logs_page(request):
    return render(request, "student/logs.html")


@student_only
@require_GET
def reports_page(request):
    return render(request, "student/reports.html")


# ------------------------------------------------------------------ API
@student_only
@require_GET
def api_summary(request):
    placement = _placement(request)
    return _no_placement() if placement is None else JsonResponse(_summary(placement))


@student_only
@require_POST
def api_clock(request):
    """Toggle: clock in if no open session, otherwise clock out."""
    placement = _placement(request)
    if placement is None:
        return _no_placement()
    if placement.status != Placement.Status.ACTIVE:
        return JsonResponse({"error": "Your placement is not active."}, status=400)

    with transaction.atomic():
        locked = Placement.objects.select_for_update().get(pk=placement.pk)
        open_entry = locked.time_entries.filter(clock_out__isnull=True).first()
        now = timezone.now()
        if open_entry:
            open_entry.clock_out = max(now, open_entry.clock_in + timedelta(seconds=1))
            open_entry.save(update_fields=["clock_out"])
            action = "clocked_out"
        else:
            TimeEntry.objects.create(placement=locked, clock_in=now)
            action = "clocked_in"

    data = _summary(placement)
    data["action"] = action
    return JsonResponse(data)


@student_only
@require_GET
def api_hours_by_day(request):
    """Last 14 days of rendered hours, for the Chart.js bar chart."""
    placement = _placement(request)
    if placement is None:
        return _no_placement()
    today = timezone.localdate()
    start = today - timedelta(days=13)
    start_dt = timezone.make_aware(datetime.combine(start, time.min))
    buckets = {start + timedelta(days=i): 0.0 for i in range(14)}
    for e in placement.time_entries.filter(clock_out__isnull=False, clock_in__gte=start_dt):
        day = timezone.localtime(e.clock_in).date()
        if day in buckets:
            buckets[day] += (e.clock_out - e.clock_in).total_seconds() / 3600
    return JsonResponse({
        "labels": [d.strftime("%b %d") for d in buckets],
        "hours": [round(h, 2) for h in buckets.values()],
    })


@student_only
@require_http_methods(["GET", "POST"])
def api_logs(request):
    placement = _placement(request)
    if placement is None:
        return _no_placement()

    if request.method == "GET":
        return JsonResponse({"logs": [_log_json(l) for l in placement.logs.all()]})

    data = _json_body(request)
    if data is None:
        return JsonResponse({"error": "Invalid request body."}, status=400)
    form = DailyLogForm(data, placement=placement)
    if not form.is_valid():
        return JsonResponse({"error": "Please fix the highlighted fields.", "errors": _form_errors(form)}, status=400)
    try:
        log = DailyLog.objects.create(placement=placement, **form.cleaned_data)
    except IntegrityError:  # two quick double-clicks
        return JsonResponse({"error": "You already submitted a log for this date.", "errors": {"log_date": ["Already submitted."]}}, status=400)
    return JsonResponse(_log_json(log), status=201)


@student_only
@require_http_methods(["GET", "POST"])
def api_reports(request):
    placement = _placement(request)
    if placement is None:
        return _no_placement()

    if request.method == "GET":
        return JsonResponse({"reports": [_report_json(r) for r in placement.weekly_reports.all()]})

    form = WeeklyReportForm(request.POST, request.FILES, placement=placement)
    if not form.is_valid():
        return JsonResponse({"error": "Please fix the highlighted fields.", "errors": _form_errors(form)}, status=400)
    try:
        report = WeeklyReport.objects.create(
            placement=placement, week_start=form.cleaned_data["week_start"], pdf_file=form.cleaned_data["pdf_file"],
        )
    except IntegrityError:
        return JsonResponse({"error": "A report for this week was already uploaded.", "errors": {"week_start": ["Already uploaded."]}}, status=400)
    return JsonResponse(_report_json(report), status=201)


@student_only
@require_http_methods(["PUT"])
def api_log_detail(request, pk):
    """Edit and resubmit a daily log that the advisor sent back for revision."""
    placement = _placement(request)
    if placement is None:
        return _no_placement()
    data = _json_body(request)
    if data is None:
        return JsonResponse({"error": "Invalid request body."}, status=400)
    form = DailyLogEditForm(data)
    if not form.is_valid():
        return JsonResponse({"error": "Please fix the highlighted fields.", "errors": _form_errors(form)}, status=400)

    # One atomic UPDATE: only this student's own log, and only while it is in REVISION.
    updated = DailyLog.objects.filter(pk=pk, placement=placement, status=ReviewStatus.REVISION).update(
        activities=form.cleaned_data["activities"], learnings=form.cleaned_data["learnings"],
        status=ReviewStatus.SUBMITTED, updated_at=timezone.now(),
    )
    if updated == 0:
        if not DailyLog.objects.filter(pk=pk, placement=placement).exists():
            return JsonResponse({"error": "Not found."}, status=404)
        return JsonResponse({"error": "Only entries sent back for revision can be edited."}, status=400)
    return JsonResponse(_log_json(DailyLog.objects.get(pk=pk)))


@student_only
@require_POST
def api_report_resubmit(request, pk):
    """Replace the PDF of a weekly report that the advisor sent back for revision."""
    placement = _placement(request)
    if placement is None:
        return _no_placement()
    form = ReportFileForm(request.POST, request.FILES)
    if not form.is_valid():
        return JsonResponse({"error": "Please fix the highlighted fields.", "errors": _form_errors(form)}, status=400)

    with transaction.atomic():
        report = WeeklyReport.objects.select_for_update().filter(pk=pk, placement=placement).first()
        if report is None:
            return JsonResponse({"error": "Not found."}, status=404)
        if report.status != ReviewStatus.REVISION:
            return JsonResponse({"error": "Only reports sent back for revision can be replaced."}, status=400)
        storage, old_name = report.pdf_file.storage, report.pdf_file.name
        report.pdf_file = form.cleaned_data["pdf_file"]
        report.status = ReviewStatus.SUBMITTED
        report.save(update_fields=["pdf_file", "status"])

    try:                       # remove the superseded file so old PDFs don't pile up
        storage.delete(old_name)
    except OSError:
        pass
    return JsonResponse(_report_json(report))


@student_only
@require_GET
def export_hours_csv(request):
    """The student's own completed clock-in/out sessions as CSV."""
    placement = _placement(request)
    if placement is None:
        return HttpResponse("No OJT placement is assigned to you yet.", status=400, content_type="text/plain")
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="my_hours_{timezone.localdate()}.csv"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(["Date", "Clock in", "Clock out", "Hours"])
    total = 0.0
    entries = placement.time_entries.filter(clock_out__isnull=False).order_by("clock_in")
    for e in entries:
        start, end = timezone.localtime(e.clock_in), timezone.localtime(e.clock_out)
        writer.writerow([start.strftime("%Y-%m-%d"), start.strftime("%H:%M"), end.strftime("%H:%M"), e.hours])
        total += e.hours
    writer.writerow(["", "", "Total hours", round(total, 2)])
    audit.record(request, AuditLog.Action.CSV_EXPORT, detail="own hours")
    return response
