from django.test import TestCase
from django.urls import reverse

from .models import User


class RBACTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student = User.objects.create_user("stu", "stu@x.com", "Pass12345!", role=User.Role.STUDENT)
        cls.advisor = User.objects.create_user("adv", "adv@x.com", "Pass12345!", role=User.Role.ADVISOR)

    def test_anonymous_redirected_to_login(self):
        r = self.client.get("/student/dashboard/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/accounts/login/", r["Location"])

    def test_anonymous_api_gets_401(self):
        self.assertEqual(self.client.get("/api/me/").status_code, 401)

    def test_student_cannot_open_advisor_pages(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get("/advisor/dashboard/").status_code, 403)

    def test_advisor_cannot_open_student_pages(self):
        self.client.force_login(self.advisor)
        self.assertEqual(self.client.get("/student/dashboard/").status_code, 403)

    def test_each_role_reaches_own_dashboard(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get("/student/dashboard/").status_code, 200)
        self.client.force_login(self.advisor)
        self.assertEqual(self.client.get("/advisor/dashboard/").status_code, 200)

    def test_home_redirects_by_role(self):
        self.client.force_login(self.advisor)
        self.assertRedirects(self.client.get("/"), reverse("advisor_dashboard"))

    def test_api_me_returns_json(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get("/api/me/").json()["role"], "STUDENT")


class AuthTests(TestCase):
    def test_register_forces_student_role_and_hashes_password(self):
        r = self.client.post(reverse("register"), {
            "username": "newbie", "first_name": "N", "last_name": "B", "email": "n@x.com",
            "password1": "Str0ng-Pass-123", "password2": "Str0ng-Pass-123",
            "role": "ADVISOR",  # tampering attempt - must be ignored
        })
        self.assertEqual(r.status_code, 302)
        u = User.objects.get(username="newbie")
        self.assertEqual(u.role, User.Role.STUDENT)
        self.assertTrue(u.password.startswith("pbkdf2_sha256$"))

    def test_logout_requires_post(self):
        u = User.objects.create_user("a", "a@x.com", "Pass12345!")
        self.client.force_login(u)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assertEqual(self.client.post(reverse("logout")).status_code, 302)

    def test_csrf_enforced_on_login(self):
        from django.test import Client
        c = Client(enforce_csrf_checks=True)
        r = c.post(reverse("login"), {"username": "x", "password": "y"})
        self.assertEqual(r.status_code, 403)


class LoginRedirectTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User.objects.create_user("adv", "adv@x.com", "Pass12345!", role=User.Role.ADVISOR)

    def _login(self, next_url):
        return self.client.post(
            reverse("login") + f"?next={next_url}",
            {"username": "adv", "password": "Pass12345!", "next": next_url},
        )

    def test_next_for_wrong_role_is_ignored(self):
        r = self._login("/student/dashboard/")          # a page an advisor may not open
        self.assertRedirects(r, reverse("home"), fetch_redirect_response=False)

    def test_next_for_allowed_page_is_followed(self):
        r = self._login("/advisor/reviews/")
        self.assertRedirects(r, "/advisor/reviews/", fetch_redirect_response=False)

    def test_external_next_is_ignored(self):
        r = self._login("https://evil.example/")
        self.assertRedirects(r, reverse("home"), fetch_redirect_response=False)
