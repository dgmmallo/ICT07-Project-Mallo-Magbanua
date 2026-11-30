"""Advisor pages and JSON endpoints (RBAC: /advisor/ and /api/advisor/ are ADVISOR-only).
Every query is scoped to placements where placement.advisor == request.user, so an advisor
can never read or change another advisor's trainees (no IDOR)."""
import csv
import json
from collections import Counter, defaultdict

from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from . import audit
from .decorators import role_required
from .forms import ReviewForm
from .models import AuditLog, DailyLog, Placement, ReviewStatus, TimeEntry, User, WeeklyReport
from .risk import RISK_LABELS, compute_risk

advisor_only = role_required(User.Role.ADVISOR)


# ------------------------------------------------------------------ helpers
def _json_body(request):
    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _form_errors(form):
    return {f: [e["message"] for e in errs] for f, errs in form.errors.get_json_data().items()}


def _display_name(user):
    return user.get_full_name() or user.username


def _trainee_rows(advisor):
    placements = (
        Placement.objects.filter(advisor=advisor)
        .select_related("student", "company")
        .annotate(
            pending_logs=Count("logs", filter=Q(logs__status=ReviewStatus.SUBMITTED), distinct=True),
            pending_reports=Count("weekly_reports", filter=Q(weekly_reports__status=ReviewStatus.SUBMITTED), distinct=True),
        )
    )
    hours = defaultdict(float)
    sessions = TimeEntry.objects.filter(placement__advisor=advisor, clock_out__isnull=False)
    for pid, clock_in, clock_out in sessions.values_list("placement_id", "clock_in", "clock_out"):
        hours[pid] += (clock_out - clock_in).total_seconds() / 3600

    today = timezone.localdate()
    rows = []
    for p in placements:
        rendered = round(hours.get(p.id, 0.0), 2)
        risk = compute_risk(
            status=p.status, required_hours=p.required_hours, rendered_hours=rendered,
            start_date=p.start_date, end_date=p.end_date, today=today,
        )
        rows.append({
            "placement_id": p.id,
            "name": _display_name(p.student),
            "username": p.student.username,
            "company": p.company.name,
            "placement_status": p.get_status_display(),
            "start_date": p.start_date.isoformat(),
            "end_date": p.end_date.isoformat(),
            "rendered_hours": rendered,
            "required_hours": p.required_hours,
            "progress_percent": min(100.0, round(rendered / p.required_hours * 100, 1)),
            "risk": risk,
            "risk_display": RISK_LABELS[risk],
            "pending_logs": p.pending_logs,
            "pending_reports": p.pending_reports,
        })
    rows.sort(key=lambda r: r["name"].lower())
    return rows


def _filter_rows(rows, risk, q):
    if risk != "ALL":
        rows = [r for r in rows if r["risk"] == risk]
    if q:
        rows = [r for r in rows if q in r["name"].lower() or q in r["username"].lower() or q in r["company"].lower()]
    return rows


# ------------------------------------------------------------------ pages
@advisor_only
@require_GET
def reviews_page(request):
    return render(request, "advisor/reviews.html")


@advisor_only
@require_GET
def report_download(request, pk):
    # 404 (not 403) when it belongs to someone else, so existence isn't leaked
    report = get_object_or_404(WeeklyReport.objects.select_related("placement__student"), pk=pk, placement__advisor=request.user)
    try:
        handle = report.pdf_file.open("rb")
    except (FileNotFoundError, ValueError):
        raise Http404("File missing")
    audit.record(request, AuditLog.Action.REPORT_DOWNLOAD,
                 detail=f"report #{report.pk} ({report.placement.student.username}, week {report.week_start})")
    filename = f"{report.placement.student.username}_week_{report.week_start}.pdf"
    return FileResponse(handle, content_type="application/pdf", as_attachment=True, filename=filename)


# ------------------------------------------------------------------ API: dashboard
@advisor_only
@require_GET
def api_summary(request):
    rows = _trainee_rows(request.user)
    counts = Counter(r["risk"] for r in rows)
    return JsonResponse({
        "trainees": len(rows),
        "pending_logs": sum(r["pending_logs"] for r in rows),
        "pending_reports": sum(r["pending_reports"] for r in rows),
        "risk": {k: counts.get(k, 0) for k in RISK_LABELS},
        "risk_labels": RISK_LABELS,
    })


@advisor_only
@require_GET
def api_trainees(request):
    risk = request.GET.get("risk", "ALL").strip().upper() or "ALL"
    if risk != "ALL" and risk not in RISK_LABELS:
        return JsonResponse({"error": "Unknown risk filter."}, status=400)
    q = request.GET.get("q", "").strip().lower()[:50]

    rows = _filter_rows(_trainee_rows(request.user), risk, q)
    return JsonResponse({"trainees": rows})


# ------------------------------------------------------------------ API: review queues
def _status_filter(request):
    status = request.GET.get("status", ReviewStatus.SUBMITTED).strip().upper()
    if status != "ALL" and status not in ReviewStatus.values:
        return None
    return status


@advisor_only
@require_GET
def api_logs(request):
    status = _status_filter(request)
    if status is None:
        return JsonResponse({"error": "Unknown status filter."}, status=400)
    qs = DailyLog.objects.filter(placement__advisor=request.user).select_related("placement__student", "placement__company")
    if status != "ALL":
        qs = qs.filter(status=status)
    return JsonResponse({"logs": [{
        "id": l.id, "student": _display_name(l.placement.student), "company": l.placement.company.name,
        "log_date": l.log_date.isoformat(), "activities": l.activities, "learnings": l.learnings,
        "status": l.status, "status_display": l.get_status_display(), "advisor_comment": l.advisor_comment,
    } for l in qs.order_by("log_date")[:100]]})


@advisor_only
@require_GET
def api_reports(request):
    status = _status_filter(request)
    if status is None:
        return JsonResponse({"error": "Unknown status filter."}, status=400)
    qs = WeeklyReport.objects.filter(placement__advisor=request.user).select_related("placement__student", "placement__company")
    if status != "ALL":
        qs = qs.filter(status=status)
    return JsonResponse({"reports": [{
        "id": r.id, "student": _display_name(r.placement.student), "company": r.placement.company.name,
        "week_start": r.week_start.isoformat(), "status": r.status, "status_display": r.get_status_display(),
        "advisor_comment": r.advisor_comment,
    } for r in qs.order_by("week_start")[:100]]})


def _review(request, model, pk, action, extra=None):
    data = _json_body(request)
    if data is None:
        return JsonResponse({"error": "Invalid request body."}, status=400)
    form = ReviewForm(data)
    if not form.is_valid():
        return JsonResponse({"error": "Please fix the highlighted fields.", "errors": _form_errors(form)}, status=400)

    decision = form.cleaned_data["decision"]
    # One atomic UPDATE: only a SUBMITTED item that belongs to this advisor can change.
    updated = model.objects.filter(pk=pk, status=ReviewStatus.SUBMITTED, placement__advisor=request.user).update(
        status=decision, advisor_comment=form.cleaned_data["comment"],
        reviewed_by=request.user, reviewed_at=timezone.now(), **(extra or {}),
    )
    if updated == 0:
        if not model.objects.filter(pk=pk, placement__advisor=request.user).exists():
            return JsonResponse({"error": "Not found."}, status=404)
        return JsonResponse({"error": "This item was already reviewed."}, status=400)
    audit.record(request, action, detail=f"#{pk} -> {decision}")
    return JsonResponse({"id": pk, "status": decision, "status_display": ReviewStatus(decision).label})


@advisor_only
@require_POST
def api_review_log(request, pk):
    return _review(request, DailyLog, pk, AuditLog.Action.REVIEW_LOG, extra={"updated_at": timezone.now()})


@advisor_only
@require_POST
def api_review_report(request, pk):
    return _review(request, WeeklyReport, pk, AuditLog.Action.REVIEW_REPORT)


# ------------------------------------------------------------------ CSV export
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe(value):
    """Stop spreadsheet formula injection: text starting with = + - @ is prefixed with a quote."""
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


@advisor_only
@require_GET
def export_hours_csv(request):
    """Trainee hours as CSV. Honours the same ?risk= and ?q= filters as the dashboard table."""
    risk = request.GET.get("risk", "ALL").strip().upper() or "ALL"
    if risk != "ALL" and risk not in RISK_LABELS:
        return HttpResponse("Unknown risk filter.", status=400, content_type="text/plain")
    q = request.GET.get("q", "").strip().lower()[:50]
    rows = _filter_rows(_trainee_rows(request.user), risk, q)

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="trainee_hours_{timezone.localdate()}.csv"'
    response.write("\ufeff")          # BOM so Excel opens UTF-8 names correctly
    writer = csv.writer(response)
    writer.writerow(["Trainee", "Username", "Company", "Placement status", "Start date", "End date",
                     "Required hours", "Rendered hours", "Progress %", "Risk status", "Pending logs", "Pending reports"])
    for r in rows:
        writer.writerow([_csv_safe(v) for v in (
            r["name"], r["username"], r["company"], r["placement_status"], r["start_date"], r["end_date"],
            r["required_hours"], r["rendered_hours"], r["progress_percent"], r["risk_display"],
            r["pending_logs"], r["pending_reports"],
        )])
    audit.record(request, AuditLog.Action.CSV_EXPORT, detail=f"trainee hours, risk={risk}, rows={len(rows)}")
    return response
