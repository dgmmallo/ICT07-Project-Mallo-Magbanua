import json
import shutil
import tempfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import Company, Placement, User

TMP_MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class StudentApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        today = timezone.localdate()
        cls.advisor = User.objects.create_user("adv", "adv@x.com", "Pass12345!", role=User.Role.ADVISOR)
        cls.student = User.objects.create_user("stu", "stu@x.com", "Pass12345!", role=User.Role.STUDENT)
        cls.no_placement = User.objects.create_user("np", "np@x.com", "Pass12345!", role=User.Role.STUDENT)
        company = Company.objects.create(name="Acme")
        cls.placement = Placement.objects.create(
            student=cls.student, advisor=cls.advisor, company=company, required_hours=100,
            start_date=today - timedelta(days=30), end_date=today + timedelta(days=30),
        )
        cls.today = today

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.client.force_login(self.student)

    def _post_json(self, url, payload):
        return self.client.post(url, data=json.dumps(payload), content_type="application/json")

    # ---- access control
    def test_advisor_blocked_from_student_api(self):
        self.client.force_login(self.advisor)
        self.assertEqual(self.client.get("/api/student/summary/").status_code, 403)
        self.assertEqual(self.client.get("/student/logs/").status_code, 403)

    def test_student_pages_render(self):
        for url in ("/student/dashboard/", "/student/logs/", "/student/reports/"):
            self.assertEqual(self.client.get(url).status_code, 200)

    def test_student_without_placement_gets_400(self):
        self.client.force_login(self.no_placement)
        self.assertEqual(self.client.get("/api/student/summary/").status_code, 400)
        self.assertEqual(self.client.post("/api/student/clock/").status_code, 400)

    # ---- clock in / out
    def test_clock_toggle(self):
        r1 = self.client.post("/api/student/clock/").json()
        self.assertEqual(r1["action"], "clocked_in")
        self.assertIsNotNone(r1["open_entry"])
        r2 = self.client.post("/api/student/clock/").json()
        self.assertEqual(r2["action"], "clocked_out")
        self.assertIsNone(r2["open_entry"])
        self.assertEqual(self.placement.time_entries.count(), 1)

    def test_clock_requires_post(self):
        self.assertEqual(self.client.get("/api/student/clock/").status_code, 405)

    def test_hours_by_day_returns_14_points(self):
        data = self.client.get("/api/student/hours-by-day/").json()
        self.assertEqual(len(data["labels"]), 14)
        self.assertEqual(len(data["hours"]), 14)

    # ---- daily logs
    def test_create_log_and_list(self):
        yesterday = (self.today - timedelta(days=1)).isoformat()
        r = self._post_json("/api/student/logs/", {"log_date": yesterday, "activities": "Did things", "learnings": ""})
        self.assertEqual(r.status_code, 201)
        logs = self.client.get("/api/student/logs/").json()["logs"]
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["status"], "SUBMITTED")

    def test_duplicate_log_rejected(self):
        d = (self.today - timedelta(days=1)).isoformat()
        self._post_json("/api/student/logs/", {"log_date": d, "activities": "a"})
        r = self._post_json("/api/student/logs/", {"log_date": d, "activities": "b"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("log_date", r.json()["errors"])

    def test_future_and_blank_log_rejected(self):
        future = (self.today + timedelta(days=1)).isoformat()
        r = self._post_json("/api/student/logs/", {"log_date": future, "activities": "x"})
        self.assertIn("log_date", r.json()["errors"])
        r = self._post_json("/api/student/logs/", {"log_date": self.today.isoformat(), "activities": "   "})
        self.assertIn("activities", r.json()["errors"])

    def test_bad_json_rejected(self):
        r = self.client.post("/api/student/logs/", data="not json", content_type="application/json")
        self.assertEqual(r.status_code, 400)

    def test_student_only_sees_own_logs(self):
        self._post_json("/api/student/logs/", {"log_date": self.today.isoformat(), "activities": "mine"})
        self.client.force_login(self.no_placement)
        self.assertEqual(self.client.get("/api/student/logs/").status_code, 400)

    # ---- weekly reports
    def _monday(self, weeks_back=1):
        return self.today - timedelta(days=self.today.weekday()) - timedelta(weeks=weeks_back)

    def test_upload_valid_pdf(self):
        f = SimpleUploadedFile("week1.pdf", b"%PDF-1.4 test", content_type="application/pdf")
        r = self.client.post("/api/student/reports/", {"week_start": self._monday().isoformat(), "pdf_file": f})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(len(self.client.get("/api/student/reports/").json()["reports"]), 1)

    def test_upload_rejects_fake_pdf_and_non_monday_and_duplicates(self):
        monday = self._monday().isoformat()
        bad = SimpleUploadedFile("x.pdf", b"just text")
        r = self.client.post("/api/student/reports/", {"week_start": monday, "pdf_file": bad})
        self.assertIn("pdf_file", r.json()["errors"])

        tuesday = (self._monday() + timedelta(days=1)).isoformat()
        ok = SimpleUploadedFile("x.pdf", b"%PDF-1.4 ok")
        r = self.client.post("/api/student/reports/", {"week_start": tuesday, "pdf_file": ok})
        self.assertIn("week_start", r.json()["errors"])

        ok1 = SimpleUploadedFile("a.pdf", b"%PDF-1.4 ok")
        self.assertEqual(self.client.post("/api/student/reports/", {"week_start": monday, "pdf_file": ok1}).status_code, 201)
        ok2 = SimpleUploadedFile("b.pdf", b"%PDF-1.4 ok")
        r = self.client.post("/api/student/reports/", {"week_start": monday, "pdf_file": ok2})
        self.assertIn("week_start", r.json()["errors"])
