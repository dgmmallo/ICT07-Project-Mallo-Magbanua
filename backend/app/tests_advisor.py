import shutil
import tempfile
from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

import json

from .models import Company, DailyLog, Placement, User, WeeklyReport
from .risk import AT_RISK, BEHIND, COMPLETED, INACTIVE, ON_TRACK, compute_risk

TMP_MEDIA = tempfile.mkdtemp()


class RiskTests(SimpleTestCase):
    base = dict(required_hours=300, start_date=date(2026, 1, 1), end_date=date(2026, 3, 1))  # 59 days

    def r(self, rendered, today=date(2026, 1, 30), status="ACTIVE"):  # ~49% elapsed -> ~147h expected
        return compute_risk(status=status, rendered_hours=rendered, today=today, **self.base)

    def test_levels(self):
        self.assertEqual(self.r(150), ON_TRACK)
        self.assertEqual(self.r(110), BEHIND)
        self.assertEqual(self.r(20), AT_RISK)

    def test_completed_and_dropped(self):
        self.assertEqual(self.r(300), COMPLETED)
        self.assertEqual(self.r(0, status="COMPLETED"), COMPLETED)
        self.assertEqual(self.r(0, status="DROPPED"), INACTIVE)

    def test_too_early_is_on_track(self):
        self.assertEqual(self.r(0, today=date(2026, 1, 1)), ON_TRACK)


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class AdvisorApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        today = timezone.localdate()
        mk = lambda name, role: User.objects.create_user(name, f"{name}@x.com", "Pass12345!", role=role, first_name=name.title())
        cls.adv1, cls.adv2 = mk("adv1", "ADVISOR"), mk("adv2", "ADVISOR")
        cls.s1, cls.s2, cls.s3 = mk("stu1", "STUDENT"), mk("stu2", "STUDENT"), mk("stu3", "STUDENT")
        company = Company.objects.create(name="Acme")
        span = dict(start_date=today - timedelta(days=44), end_date=today + timedelta(days=44), required_hours=300)
        cls.p1 = Placement.objects.create(student=cls.s1, advisor=cls.adv1, company=company, **span)
        cls.p2 = Placement.objects.create(student=cls.s2, advisor=cls.adv2, company=company, **span)   # other advisor
        cls.p3 = Placement.objects.create(student=cls.s3, advisor=cls.adv1, company=company, status="DROPPED", **span)
        cls.log1 = DailyLog.objects.create(placement=cls.p1, log_date=today - timedelta(days=1), activities="mine")
        cls.log2 = DailyLog.objects.create(placement=cls.p2, log_date=today - timedelta(days=1), activities="theirs")
        monday = today - timedelta(days=today.weekday()) - timedelta(weeks=1)
        cls.rep1 = WeeklyReport.objects.create(placement=cls.p1, week_start=monday, pdf_file=SimpleUploadedFile("w.pdf", b"%PDF-1.4 hello"))
        cls.rep2 = WeeklyReport.objects.create(placement=cls.p2, week_start=monday, pdf_file=SimpleUploadedFile("w.pdf", b"%PDF-1.4 other"))

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.client.force_login(self.adv1)

    def post(self, url, payload):
        return self.client.post(url, data=json.dumps(payload), content_type="application/json")

    # ---- access control
    def test_student_blocked_from_advisor_endpoints(self):
        self.client.force_login(self.s1)
        for url in ("/api/advisor/summary/", "/api/advisor/trainees/", "/advisor/reviews/", f"/advisor/reports/{self.rep1.id}/download/"):
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_pages_render(self):
        for url in ("/advisor/dashboard/", "/advisor/reviews/"):
            self.assertEqual(self.client.get(url).status_code, 200)

    # ---- dashboard data
    def test_trainees_scoped_to_own_placements(self):
        names = {t["username"] for t in self.client.get("/api/advisor/trainees/").json()["trainees"]}
        self.assertEqual(names, {"stu1", "stu3"})

    def test_risk_filter_and_search(self):
        rows = self.client.get("/api/advisor/trainees/?risk=AT_RISK").json()["trainees"]
        self.assertEqual([t["username"] for t in rows], ["stu1"])       # 0h at ~50% elapsed
        rows = self.client.get("/api/advisor/trainees/?risk=INACTIVE").json()["trainees"]
        self.assertEqual([t["username"] for t in rows], ["stu3"])       # dropped
        rows = self.client.get("/api/advisor/trainees/?q=STU3").json()["trainees"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(self.client.get("/api/advisor/trainees/?risk=BOGUS").status_code, 400)

    def test_summary_counts(self):
        s = self.client.get("/api/advisor/summary/").json()
        self.assertEqual((s["trainees"], s["pending_logs"], s["pending_reports"]), (2, 1, 1))
        self.assertEqual(s["risk"]["AT_RISK"], 1)
        self.assertEqual(s["risk"]["INACTIVE"], 1)

    # ---- review queues
    def test_queues_only_show_own(self):
        logs = self.client.get("/api/advisor/logs/").json()["logs"]
        self.assertEqual([l["id"] for l in logs], [self.log1.id])
        reps = self.client.get("/api/advisor/reports/?status=ALL").json()["reports"]
        self.assertEqual([r["id"] for r in reps], [self.rep1.id])
        self.assertEqual(self.client.get("/api/advisor/logs/?status=NOPE").status_code, 400)

    # ---- reviewing
    def test_approve_log_records_reviewer(self):
        r = self.post(f"/api/advisor/logs/{self.log1.id}/review/", {"decision": "APPROVED", "comment": "ok"})
        self.assertEqual(r.status_code, 200)
        self.log1.refresh_from_db()
        self.assertEqual((self.log1.status, self.log1.reviewed_by_id, self.log1.advisor_comment), ("APPROVED", self.adv1.id, "ok"))
        self.assertIsNotNone(self.log1.reviewed_at)

    def test_revision_requires_comment(self):
        r = self.post(f"/api/advisor/logs/{self.log1.id}/review/", {"decision": "REVISION", "comment": "  "})
        self.assertEqual(r.status_code, 400)
        self.assertIn("comment", r.json()["errors"])
        self.log1.refresh_from_db()
        self.assertEqual(self.log1.status, "SUBMITTED")

    def test_cannot_review_twice(self):
        url = f"/api/advisor/reports/{self.rep1.id}/review/"
        self.assertEqual(self.post(url, {"decision": "APPROVED"}).status_code, 200)
        self.assertEqual(self.post(url, {"decision": "REVISION", "comment": "x"}).status_code, 400)

    def test_cannot_review_other_advisors_items(self):
        self.assertEqual(self.post(f"/api/advisor/logs/{self.log2.id}/review/", {"decision": "APPROVED"}).status_code, 404)
        self.assertEqual(self.post(f"/api/advisor/reports/{self.rep2.id}/review/", {"decision": "APPROVED"}).status_code, 404)
        self.log2.refresh_from_db()
        self.assertEqual(self.log2.status, "SUBMITTED")

    def test_invalid_decision_and_method(self):
        self.assertEqual(self.post(f"/api/advisor/logs/{self.log1.id}/review/", {"decision": "HACK"}).status_code, 400)
        self.assertEqual(self.client.get(f"/api/advisor/logs/{self.log1.id}/review/").status_code, 405)

    # ---- PDF download
    def test_download_own_report(self):
        r = self.client.get(f"/advisor/reports/{self.rep1.id}/download/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertIn("attachment", r["Content-Disposition"])
        self.assertEqual(b"".join(r.streaming_content), b"%PDF-1.4 hello")

    def test_cannot_download_other_advisors_report(self):
        self.assertEqual(self.client.get(f"/advisor/reports/{self.rep2.id}/download/").status_code, 404)
