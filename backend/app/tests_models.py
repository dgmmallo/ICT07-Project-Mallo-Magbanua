from datetime import date, datetime, timedelta, timezone as dt_tz

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import Company, DailyLog, Placement, TimeEntry, User, WeeklyReport
from .validators import validate_pdf


class SchemaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.advisor = User.objects.create_user("adv", "adv@x.com", "Pass12345!", role=User.Role.ADVISOR)
        cls.student = User.objects.create_user("stu", "stu@x.com", "Pass12345!", role=User.Role.STUDENT)
        cls.company = Company.objects.create(name="Acme Corp")
        cls.placement = Placement.objects.create(
            student=cls.student, advisor=cls.advisor, company=cls.company,
            required_hours=100, start_date=date(2026, 11, 1), end_date=date(2026, 12, 31),
        )

    def _entry(self, start_hour, end_hour, day=2):
        base = datetime(2026, 11, day, tzinfo=dt_tz.utc)
        return TimeEntry.objects.create(
            placement=self.placement,
            clock_in=base + timedelta(hours=start_hour),
            clock_out=base + timedelta(hours=end_hour) if end_hour else None,
        )

    def test_rendered_hours_and_progress(self):
        self._entry(8, 16, day=2)      # 8h
        self._entry(8, 12, day=3)      # 4h
        self._entry(8, None, day=4)    # still clocked in: not counted
        self.assertEqual(self.placement.rendered_hours, 12.0)
        self.assertEqual(self.placement.progress_percent, 12.0)

    def test_clock_out_must_be_after_clock_in(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self._entry(10, 9)

    def test_one_log_per_day(self):
        DailyLog.objects.create(placement=self.placement, log_date=date(2026, 11, 2), activities="a")
        with self.assertRaises(IntegrityError), transaction.atomic():
            DailyLog.objects.create(placement=self.placement, log_date=date(2026, 11, 2), activities="b")

    def test_student_has_only_one_placement(self):
        other = Company.objects.create(name="Other Inc")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Placement.objects.create(
                student=self.student, advisor=self.advisor, company=other,
                start_date=date(2026, 11, 1), end_date=date(2026, 12, 1),
            )

    def test_placement_rejects_wrong_roles(self):
        bad = Placement(student=self.advisor, advisor=self.advisor, company=self.company,
                        start_date=date(2026, 11, 1), end_date=date(2026, 12, 1))
        with self.assertRaises(ValidationError):
            bad.clean()

    def test_weekly_report_week_must_be_monday(self):
        r = WeeklyReport(placement=self.placement, week_start=date(2026, 11, 3))  # a Tuesday
        with self.assertRaises(ValidationError):
            r.clean()


class PdfValidatorTests(TestCase):
    def test_accepts_real_pdf(self):
        validate_pdf(SimpleUploadedFile("r.pdf", b"%PDF-1.4 fake body"))

    def test_rejects_wrong_extension(self):
        with self.assertRaises(ValidationError):
            validate_pdf(SimpleUploadedFile("r.exe", b"%PDF-1.4"))

    def test_rejects_fake_pdf_content(self):
        with self.assertRaises(ValidationError):
            validate_pdf(SimpleUploadedFile("r.pdf", b"not a pdf at all"))

    def test_rejects_oversize(self):
        with self.assertRaises(ValidationError):
            validate_pdf(SimpleUploadedFile("r.pdf", b"%PDF-" + b"0" * (5 * 1024 * 1024)))
