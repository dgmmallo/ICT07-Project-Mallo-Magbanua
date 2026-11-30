import uuid
from datetime import timedelta

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from .validators import validate_pdf


# =====================================================================
# Users
# =====================================================================
class User(AbstractUser):
    """Custom user with a role. Passwords are hashed by Django (PBKDF2 + salt)."""

    class Role(models.TextChoices):
        STUDENT = "STUDENT", "Student Trainee"
        ADVISOR = "ADVISOR", "Faculty Advisor / Industry Mentor"

    email = models.EmailField("email address", unique=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STUDENT, db_index=True)

    @property
    def is_student(self):
        return self.role == self.Role.STUDENT

    @property
    def is_advisor(self):
        return self.role == self.Role.ADVISOR

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.role})"


class ReviewStatus(models.TextChoices):
    SUBMITTED = "SUBMITTED", "Submitted"
    APPROVED = "APPROVED", "Approved"
    REVISION = "REVISION", "Needs revision"


# =====================================================================
# Company & Placement
# =====================================================================
class Company(models.Model):
    name = models.CharField(max_length=150, unique=True)
    address = models.CharField(max_length=255, blank=True)
    contact_person = models.CharField(max_length=120, blank=True)
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=30, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "companies"

    def __str__(self):
        return self.name


class Placement(models.Model):
    """One student's OJT assignment: who, where, supervised by whom, how many hours."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        COMPLETED = "COMPLETED", "Completed"
        DROPPED = "DROPPED", "Dropped"

    student = models.OneToOneField(
        "app.User", on_delete=models.PROTECT, related_name="placement",
        limit_choices_to={"role": "STUDENT"},
    )
    advisor = models.ForeignKey(
        "app.User", on_delete=models.PROTECT, related_name="advised_placements",
        limit_choices_to={"role": "ADVISOR"},
    )
    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="placements")
    supervisor_name = models.CharField("company supervisor", max_length=120, blank=True)
    required_hours = models.PositiveIntegerField(default=300, validators=[MinValueValidator(1)])
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE, db_index=True)

    class Meta:
        ordering = ["student__last_name"]
        constraints = [
            models.CheckConstraint(check=Q(end_date__gte=F("start_date")), name="placement_end_after_start"),
        ]

    def clean(self):
        if self.student_id and self.student.role != User.Role.STUDENT:
            raise ValidationError({"student": "Selected user is not a Student Trainee."})
        if self.advisor_id and self.advisor.role != User.Role.ADVISOR:
            raise ValidationError({"advisor": "Selected user is not an Advisor."})

    # Derived values are computed, never stored (keeps the schema in 3NF).
    @property
    def rendered_hours(self):
        total = timedelta()
        for e in self.time_entries.filter(clock_out__isnull=False):
            total += e.clock_out - e.clock_in
        return round(total.total_seconds() / 3600, 2)

    @property
    def progress_percent(self):
        return min(100.0, round(self.rendered_hours / self.required_hours * 100, 1))

    def __str__(self):
        return f"{self.student} @ {self.company}"


# =====================================================================
# Daily logs, time entries, weekly reports, evaluations
# =====================================================================
class DailyLog(models.Model):
    placement = models.ForeignKey(Placement, on_delete=models.CASCADE, related_name="logs")
    log_date = models.DateField()
    activities = models.TextField()
    learnings = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=ReviewStatus.choices, default=ReviewStatus.SUBMITTED, db_index=True)
    advisor_comment = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        "app.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_logs",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-log_date"]
        constraints = [
            models.UniqueConstraint(fields=["placement", "log_date"], name="one_log_per_day"),
        ]
        indexes = [models.Index(fields=["placement", "status"])]

    def clean(self):
        if self.log_date and self.log_date > timezone.localdate():
            raise ValidationError({"log_date": "Log date cannot be in the future."})

    def __str__(self):
        return f"Log {self.log_date} - {self.placement.student.username}"


class TimeEntry(models.Model):
    """One clock-in / clock-out session. clock_out is NULL while the student is still clocked in."""

    placement = models.ForeignKey(Placement, on_delete=models.CASCADE, related_name="time_entries")
    clock_in = models.DateTimeField()
    clock_out = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-clock_in"]
        constraints = [
            models.CheckConstraint(
                check=Q(clock_out__isnull=True) | Q(clock_out__gt=F("clock_in")),
                name="clock_out_after_clock_in",
            ),
        ]
        indexes = [models.Index(fields=["placement", "clock_in"])]

    @property
    def is_open(self):
        return self.clock_out is None

    @property
    def hours(self):
        if self.clock_out is None:
            return 0.0
        return round((self.clock_out - self.clock_in).total_seconds() / 3600, 2)

    def __str__(self):
        return f"{self.placement.student.username}: {self.clock_in:%Y-%m-%d %H:%M}"


def report_upload_path(instance, filename):
    """Server-generated name: never trust the uploaded filename (prevents path tricks/overwrites)."""
    return f"reports/placement_{instance.placement_id}/{uuid.uuid4().hex}.pdf"


class WeeklyReport(models.Model):
    placement = models.ForeignKey(Placement, on_delete=models.CASCADE, related_name="weekly_reports")
    week_start = models.DateField(help_text="Monday of the reporting week")
    pdf_file = models.FileField(upload_to=report_upload_path, validators=[validate_pdf])
    uploaded_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=10, choices=ReviewStatus.choices, default=ReviewStatus.SUBMITTED, db_index=True)
    advisor_comment = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        "app.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_reports",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-week_start"]
        constraints = [
            models.UniqueConstraint(fields=["placement", "week_start"], name="one_report_per_week"),
        ]

    def clean(self):
        if self.week_start and self.week_start.weekday() != 0:
            raise ValidationError({"week_start": "Week start must be a Monday."})

    def __str__(self):
        return f"Week of {self.week_start} - {self.placement.student.username}"


class Evaluation(models.Model):
    class Kind(models.TextChoices):
        MIDTERM = "MIDTERM", "Midterm"
        FINAL = "FINAL", "Final"

    placement = models.ForeignKey(Placement, on_delete=models.CASCADE, related_name="evaluations")
    evaluator = models.ForeignKey("app.User", on_delete=models.PROTECT, related_name="evaluations_given")
    kind = models.CharField(max_length=8, choices=Kind.choices)
    score = models.DecimalField(max_digits=5, decimal_places=2, validators=[MinValueValidator(0), MaxValueValidator(100)])
    remarks = models.TextField(blank=True)
    evaluated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["placement", "kind"], name="one_evaluation_per_kind"),
        ]

    def __str__(self):
        return f"{self.get_kind_display()} - {self.placement.student.username}: {self.score}"


# =====================================================================
# Security audit trail (append-only; also drives login rate limiting)
# =====================================================================
class AuditLog(models.Model):
    """One row per security-relevant event. Deliberately denormalised: it stores the typed username
    and IP so entries survive user deletion and can record attempts for names that don't exist."""

    class Action(models.TextChoices):
        LOGIN_SUCCESS = "LOGIN_SUCCESS", "Login success"
        LOGIN_FAILED = "LOGIN_FAILED", "Login failed"
        LOGIN_LOCKED = "LOGIN_LOCKED", "Login blocked (locked out)"
        LOGOUT = "LOGOUT", "Logout"
        REGISTER = "REGISTER", "Student registered"
        REVIEW_LOG = "REVIEW_LOG", "Daily log reviewed"
        REVIEW_REPORT = "REVIEW_REPORT", "Weekly report reviewed"
        REPORT_DOWNLOAD = "REPORT_DOWNLOAD", "Report PDF downloaded"
        CSV_EXPORT = "CSV_EXPORT", "CSV exported"

    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    actor = models.ForeignKey("app.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="audit_entries")
    username = models.CharField(max_length=150, blank=True)
    action = models.CharField(max_length=20, choices=Action.choices, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    detail = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["action", "created_at"]),
            models.Index(fields=["action", "ip_address", "created_at"]),
        ]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M:%S} {self.action} {self.username or '-'}"
