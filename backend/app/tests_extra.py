"""Extra-credit features: CSV export, login rate limiting, audit log."""
import csv
import io
import json
from datetime import timedelta

from django.contrib.auth import SESSION_KEY
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import AuditLog, Company, DailyLog, Placement, TimeEntry, User

HEADER_COLS = ["Trainee", "Username", "Company", "Placement status", "Start date", "End date",
               "Required hours", "Rendered hours", "Progress %", "Risk status", "Pending logs", "Pending reports"]


def parse_csv(response):
    return list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))


class CsvExportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        today = timezone.localdate()
        mk = lambda n, role, **kw: User.objects.create_user(n, f"{n}@x.com", "Pass12345!", role=role, **kw)
        cls.adv1, cls.adv2 = mk("adv1", "ADVISOR"), mk("adv2", "ADVISOR")
        cls.s1 = mk("s1", "STUDENT", first_name="Ana", last_name="Cruz")
        cls.s2 = mk("s2", "STUDENT", first_name="=cmd|' /C calc'!A0", last_name="Evil")   # formula injection attempt
        cls.s3 = mk("s3", "STUDENT")                                                       # other advisor's trainee
        cls.nop = mk("nop", "STUDENT")                                                     # no placement
        company = Company.objects.create(name="Acme")
        span = dict(company=company, start_date=today - timedelta(days=44), end_date=today + timedelta(days=44), required_hours=300)
        cls.p1 = Placement.objects.create(student=cls.s1, advisor=cls.adv1, **span)
        Placement.objects.create(student=cls.s2, advisor=cls.adv1, **span)
        Placement.objects.create(student=cls.s3, advisor=cls.adv2, **span)
        start = timezone.now() - timedelta(hours=10)
        TimeEntry.objects.create(placement=cls.p1, clock_in=start, clock_out=start + timedelta(hours=4))

    # ---- advisor export
    def test_advisor_export_scoped_filtered_and_audited(self):
        self.client.force_login(self.adv1)
        r = self.client.get("/advisor/export/hours.csv")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r["Content-Type"].startswith("text/csv"))
        self.assertIn("attachment", r["Content-Disposition"])
        self.assertTrue(r.content.startswith(b"\xef\xbb\xbf"))
        rows = parse_csv(r)
        self.assertEqual(rows[0], HEADER_COLS)
        self.assertEqual({row[1] for row in rows[1:]}, {"s1", "s2"})            # never adv2's trainee
        s1_row = next(row for row in rows if row[1] == "s1")
        self.assertEqual(float(s1_row[7]), 4.0)
        self.assertEqual(AuditLog.objects.filter(action="CSV_EXPORT", actor=self.adv1).count(), 1)

        only_s1 = parse_csv(self.client.get("/advisor/export/hours.csv?q=s1"))
        self.assertEqual([row[1] for row in only_s1[1:]], ["s1"])
        none = parse_csv(self.client.get("/advisor/export/hours.csv?risk=COMPLETED"))
        self.assertEqual(len(none), 1)                                            # header only

    def test_formula_injection_is_neutralised(self):
        self.client.force_login(self.adv1)
        rows = parse_csv(self.client.get("/advisor/export/hours.csv"))
        evil = next(row for row in rows if row[1] == "s2")
        self.assertTrue(evil[0].startswith("'="), evil[0])

    def test_invalid_risk_filter_rejected(self):
        self.client.force_login(self.adv1)
        self.assertEqual(self.client.get("/advisor/export/hours.csv?risk=BOGUS").status_code, 400)

    def test_student_cannot_use_advisor_export(self):
        self.client.force_login(self.s1)
        self.assertEqual(self.client.get("/advisor/export/hours.csv").status_code, 403)

    def test_anonymous_redirected(self):
        self.assertEqual(self.client.get("/advisor/export/hours.csv").status_code, 302)

    # ---- student export
    def test_student_export_own_hours_with_total(self):
        self.client.force_login(self.s1)
        r = self.client.get("/student/export/hours.csv")
        self.assertEqual(r.status_code, 200)
        rows = parse_csv(r)
        self.assertEqual(rows[0], ["Date", "Clock in", "Clock out", "Hours"])
        self.assertEqual(len(rows), 3)                       # header + 1 session + total
        self.assertEqual(float(rows[-1][3]), 4.0)

    def test_student_export_requires_placement_and_role(self):
        self.client.force_login(self.nop)
        self.assertEqual(self.client.get("/student/export/hours.csv").status_code, 400)
        self.client.force_login(self.adv1)
        self.assertEqual(self.client.get("/student/export/hours.csv").status_code, 403)


class LoginRateLimitTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("victim", "v@x.com", "Pass12345!", role="STUDENT")

    def attempt(self, password="wrong-pass", username="victim", **extra):
        return self.client.post(reverse("login"), {"username": username, "password": password}, **extra)

    def fail_rows(self, n, *, minutes_ago=0, ip="127.0.0.1", username="victim"):
        when = timezone.now() - timedelta(minutes=minutes_ago)
        for i in range(n):
            AuditLog.objects.create(action="LOGIN_FAILED", username=username if username else f"u{i}", ip_address=ip, created_at=when)

    def test_five_failures_then_locked_even_with_correct_password(self):
        for _ in range(5):
            self.assertEqual(self.attempt().status_code, 200)
        r = self.attempt(password="Pass12345!")
        self.assertEqual(r.status_code, 429)
        self.assertContains(r, "Too many failed login attempts", status_code=429)
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertEqual(AuditLog.objects.filter(action="LOGIN_LOCKED", username="victim").count(), 1)

    def test_four_failures_do_not_lock(self):
        for _ in range(4):
            self.attempt()
        self.assertEqual(self.attempt(password="Pass12345!").status_code, 302)

    def test_failures_are_logged_without_passwords(self):
        self.attempt(password="Secr3tGuess!")
        entry = AuditLog.objects.get(action="LOGIN_FAILED")
        self.assertEqual((entry.username, entry.ip_address), ("victim", "127.0.0.1"))
        for e in AuditLog.objects.all():
            self.assertNotIn("Secr3tGuess!", f"{e.username}{e.detail}")

    def test_success_resets_the_counter(self):
        for _ in range(3):
            self.attempt()
        self.assertEqual(self.attempt(password="Pass12345!").status_code, 302)
        self.client.post(reverse("logout"))
        for _ in range(4):
            self.attempt()
        self.assertEqual(self.attempt(password="Pass12345!").status_code, 302)   # 4 < 5 since the success

    def test_lockout_expires(self):
        self.fail_rows(5, minutes_ago=16)
        self.assertEqual(self.attempt(password="Pass12345!").status_code, 302)

    def test_lock_is_scoped_to_username_and_ip(self):
        self.fail_rows(5, ip="10.9.9.9")                   # failures from a different address
        self.assertEqual(self.attempt(password="Pass12345!").status_code, 302)

    def test_ip_wide_lock(self):
        self.fail_rows(20, username="")                    # 20 different usernames from this IP
        self.assertEqual(self.attempt(password="Pass12345!").status_code, 429)

    def test_username_case_cannot_dodge_the_limit(self):
        for name in ("VICTIM", "Victim", "vICTIM", "VICTIM", "victiM"):
            self.attempt(username=name)
        self.assertEqual(self.attempt(password="Pass12345!").status_code, 429)

    # ---- client IP handling
    def test_forwarded_header_ignored_by_default(self):
        self.attempt(HTTP_X_FORWARDED_FOR="9.9.9.9")
        self.assertEqual(AuditLog.objects.get(action="LOGIN_FAILED").ip_address, "127.0.0.1")

    @override_settings(TRUST_PROXY_HEADERS=True)
    def test_forwarded_header_used_only_when_trusted(self):
        self.attempt(HTTP_X_FORWARDED_FOR="9.9.9.9, 10.0.0.1")
        self.attempt(HTTP_X_FORWARDED_FOR="not-an-ip")
        ips = list(AuditLog.objects.filter(action="LOGIN_FAILED").order_by("id").values_list("ip_address", flat=True))
        self.assertEqual(ips, ["9.9.9.9", None])


class AuditTrailTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        today = timezone.localdate()
        cls.adv = User.objects.create_user("adv", "adv@x.com", "Pass12345!", role="ADVISOR")
        cls.stu = User.objects.create_user("stu", "stu@x.com", "Pass12345!", role="STUDENT")
        company = Company.objects.create(name="Acme")
        cls.p = Placement.objects.create(student=cls.stu, advisor=cls.adv, company=company,
                                         start_date=today - timedelta(days=10), end_date=today + timedelta(days=10))
        cls.log = DailyLog.objects.create(placement=cls.p, log_date=today - timedelta(days=1), activities="x")

    def test_login_and_logout_are_recorded(self):
        self.client.post(reverse("login"), {"username": "stu", "password": "Pass12345!"})
        self.client.post(reverse("logout"))
        self.assertTrue(AuditLog.objects.filter(action="LOGIN_SUCCESS", actor=self.stu, username="stu").exists())
        self.assertTrue(AuditLog.objects.filter(action="LOGOUT", actor=self.stu).exists())

    def test_registration_is_recorded(self):
        self.client.post(reverse("register"), {
            "username": "newbie", "first_name": "N", "last_name": "B", "email": "n@x.com",
            "password1": "Str0ng-Pass-123", "password2": "Str0ng-Pass-123",
        })
        self.assertTrue(AuditLog.objects.filter(action="REGISTER", username="newbie").exists())

    def test_advisor_review_is_recorded(self):
        self.client.force_login(self.adv)
        r = self.client.post(f"/api/advisor/logs/{self.log.id}/review/",
                             data=json.dumps({"decision": "APPROVED", "comment": "ok"}), content_type="application/json")
        self.assertEqual(r.status_code, 200)
        entry = AuditLog.objects.get(action="REVIEW_LOG")
        self.assertEqual((entry.actor, entry.detail), (self.adv, f"#{self.log.id} -> APPROVED"))

    def test_audit_log_is_read_only_in_admin(self):
        root = User.objects.create_superuser("root", "root@x.com", "Pass12345!")
        self.client.force_login(root)
        self.assertEqual(self.client.get("/admin/app/auditlog/").status_code, 200)
        self.assertEqual(self.client.get("/admin/app/auditlog/add/").status_code, 403)
