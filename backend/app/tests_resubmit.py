import json
import shutil
import tempfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .models import Company, DailyLog, Placement, User, WeeklyReport

TMP_MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class ResubmitTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        today = timezone.localdate()
        mk = lambda n, role: User.objects.create_user(n, f"{n}@x.com", "Pass12345!", role=role)
        cls.advisor, cls.s1, cls.s2 = mk("adv", "ADVISOR"), mk("s1", "STUDENT"), mk("s2", "STUDENT")
        company = Company.objects.create(name="Acme")
        span = dict(advisor=cls.advisor, company=company, start_date=today - timedelta(days=30), end_date=today + timedelta(days=30))
        cls.p1 = Placement.objects.create(student=cls.s1, **span)
        cls.p2 = Placement.objects.create(student=cls.s2, **span)
        d = today - timedelta(days=1)
        cls.log_rev = DailyLog.objects.create(placement=cls.p1, log_date=d, activities="old", status="REVISION", advisor_comment="Be specific")
        cls.log_sub = DailyLog.objects.create(placement=cls.p1, log_date=d - timedelta(days=1), activities="x", status="SUBMITTED")
        cls.log_app = DailyLog.objects.create(placement=cls.p1, log_date=d - timedelta(days=2), activities="y", status="APPROVED")
        monday = today - timedelta(days=today.weekday()) - timedelta(weeks=1)
        cls.rep_rev = WeeklyReport.objects.create(
            placement=cls.p1, week_start=monday, status="REVISION", advisor_comment="Fix typos",
            pdf_file=SimpleUploadedFile("a.pdf", b"%PDF-1.4 old"))
        cls.rep_sub = WeeklyReport.objects.create(
            placement=cls.p1, week_start=monday - timedelta(weeks=1), status="SUBMITTED",
            pdf_file=SimpleUploadedFile("b.pdf", b"%PDF-1.4 b"))

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.client.force_login(self.s1)

    def put(self, pk, payload):
        return self.client.put(f"/api/student/logs/{pk}/", data=json.dumps(payload), content_type="application/json")

    # ---- logs
    def test_edit_log_in_revision_resubmits_it(self):
        r = self.put(self.log_rev.id, {"activities": "much better", "learnings": "lots"})
        self.assertEqual(r.status_code, 200)
        self.log_rev.refresh_from_db()
        self.assertEqual((self.log_rev.status, self.log_rev.activities), ("SUBMITTED", "much better"))
        self.assertEqual(self.log_rev.log_date, timezone.localdate() - timedelta(days=1))   # date can't change

    def test_cannot_edit_submitted_or_approved_logs(self):
        self.assertEqual(self.put(self.log_sub.id, {"activities": "hack"}).status_code, 400)
        self.assertEqual(self.put(self.log_app.id, {"activities": "hack"}).status_code, 400)
        self.log_app.refresh_from_db()
        self.assertEqual(self.log_app.activities, "y")

    def test_cannot_edit_another_students_log(self):
        self.client.force_login(self.s2)
        self.assertEqual(self.put(self.log_rev.id, {"activities": "hack"}).status_code, 404)
        self.log_rev.refresh_from_db()
        self.assertEqual(self.log_rev.status, "REVISION")

    def test_blank_activities_rejected(self):
        r = self.put(self.log_rev.id, {"activities": "   "})
        self.assertEqual(r.status_code, 400)
        self.assertIn("activities", r.json()["errors"])

    # ---- reports
    def resubmit(self, pk, name="new.pdf", content=b"%PDF-1.4 new"):
        return self.client.post(f"/api/student/reports/{pk}/resubmit/", {"pdf_file": SimpleUploadedFile(name, content)})

    def test_resubmit_report_replaces_file(self):
        storage = self.rep_rev.pdf_file.storage
        old_name = self.rep_rev.pdf_file.name
        self.assertTrue(storage.exists(old_name))
        r = self.resubmit(self.rep_rev.id)
        self.assertEqual(r.status_code, 200)
        self.rep_rev.refresh_from_db()
        self.assertEqual(self.rep_rev.status, "SUBMITTED")
        self.assertNotEqual(self.rep_rev.pdf_file.name, old_name)
        self.assertFalse(storage.exists(old_name))
        self.assertTrue(storage.exists(self.rep_rev.pdf_file.name))

    def test_resubmit_rejects_fake_pdf_and_keeps_state(self):
        r = self.resubmit(self.rep_rev.id, content=b"not a pdf")
        self.assertEqual(r.status_code, 400)
        self.assertIn("pdf_file", r.json()["errors"])
        self.rep_rev.refresh_from_db()
        self.assertEqual(self.rep_rev.status, "REVISION")

    def test_resubmit_only_when_in_revision(self):
        self.assertEqual(self.resubmit(self.rep_sub.id).status_code, 400)

    def test_cannot_resubmit_another_students_report(self):
        self.client.force_login(self.s2)
        self.assertEqual(self.resubmit(self.rep_rev.id).status_code, 404)

    # ---- summary + full round trip
    def test_summary_reports_revision_counts(self):
        self.assertEqual(self.client.get("/api/student/summary/").json()["revisions"], {"logs": 1, "reports": 1})

    def test_full_round_trip_with_advisor(self):
        adv = Client()
        adv.force_login(self.advisor)
        fresh = DailyLog.objects.create(placement=self.p1, log_date=timezone.localdate(), activities="first try")
        r = adv.post(f"/api/advisor/logs/{fresh.id}/review/", data=json.dumps({"decision": "REVISION", "comment": "add detail"}),
                     content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.put(fresh.id, {"activities": "second try with detail"}).status_code, 200)
        pending = {l["id"] for l in adv.get("/api/advisor/logs/").json()["logs"]}
        self.assertIn(fresh.id, pending)
