from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import User


class BootstrapFormMixin:
    """Adds Bootstrap 5 classes to every widget."""

    def _style_fields(self):
        for field in self.fields.values():
            css = "form-check-input" if isinstance(field.widget, forms.CheckboxInput) else "form-control"
            field.widget.attrs["class"] = f'{field.widget.attrs.get("class", "")} {css}'.strip()


class LoginForm(BootstrapFormMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()


class StudentRegistrationForm(BootstrapFormMixin, UserCreationForm):
    """Public sign-up is for Student Trainees only. Advisors are created by an admin."""

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("first_name", "last_name", "email"):
            self.fields[name].required = True
        self._style_fields()

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.STUDENT          # never trust a role from the browser
        if commit:
            user.save()
        return user


# ---------------------------------------------------------------- student feature forms
from django.core.exceptions import ValidationError  # noqa: E402
from django.utils import timezone  # noqa: E402

from .validators import validate_pdf  # noqa: E402


class DailyLogForm(forms.Form):
    """Server-side validation for the JSON log submission (second layer after the browser)."""

    log_date = forms.DateField()
    activities = forms.CharField(max_length=2000, strip=True)
    learnings = forms.CharField(max_length=2000, required=False, strip=True)

    def __init__(self, *args, placement, **kwargs):
        super().__init__(*args, **kwargs)
        self.placement = placement

    def clean_log_date(self):
        d = self.cleaned_data["log_date"]
        if d > timezone.localdate():
            raise ValidationError("Log date cannot be in the future.")
        if d < self.placement.start_date:
            raise ValidationError("Log date is before your OJT start date.")
        if self.placement.logs.filter(log_date=d).exists():
            raise ValidationError("You already submitted a log for this date.")
        return d


class WeeklyReportForm(forms.Form):
    week_start = forms.DateField()
    pdf_file = forms.FileField(validators=[validate_pdf])

    def __init__(self, *args, placement, **kwargs):
        super().__init__(*args, **kwargs)
        self.placement = placement

    def clean_week_start(self):
        d = self.cleaned_data["week_start"]
        if d.weekday() != 0:
            raise ValidationError("Week start must be a Monday.")
        if d > timezone.localdate():
            raise ValidationError("You cannot submit a report for a future week.")
        if self.placement.weekly_reports.filter(week_start=d).exists():
            raise ValidationError("A report for this week was already uploaded.")
        return d


class ReviewForm(forms.Form):
    """Advisor decision on a daily log or weekly report."""

    decision = forms.ChoiceField(choices=[("APPROVED", "Approved"), ("REVISION", "Needs revision")])
    comment = forms.CharField(max_length=1000, required=False, strip=True)

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("decision") == "REVISION" and not cleaned.get("comment"):
            self.add_error("comment", "Please add a comment explaining what needs to be fixed.")
        return cleaned


class DailyLogEditForm(forms.Form):
    """Content-only edit of a log that was sent back (the date can't change)."""

    activities = forms.CharField(max_length=2000, strip=True)
    learnings = forms.CharField(max_length=2000, required=False, strip=True)


class ReportFileForm(forms.Form):
    pdf_file = forms.FileField(validators=[validate_pdf])
