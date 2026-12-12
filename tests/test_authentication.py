from django.core import mail
from django.test import override_settings
from django.urls import reverse

from .helpers import PASSWORD, FlexCTestCase


class AuthenticationTests(FlexCTestCase):
    def test_hr_login_redirects_to_hr_dashboard(self):
        r = self.client.post(reverse("accounts:login"), {"email": "hr@test.example", "password": PASSWORD})
        self.assertRedirects(r, reverse("dashboard:hr"))

    def test_interviewer_login_redirects_to_interviewer_dashboard(self):
        r = self.client.post(reverse("accounts:login"), {"email": "INT1@test.example", "password": PASSWORD})
        self.assertRedirects(r, reverse("dashboard:interviewer"))

    def test_panel_lead_login_redirect(self):
        r = self.client.post(reverse("accounts:login"), {"email": "lead@test.example", "password": PASSWORD})
        self.assertRedirects(r, reverse("dashboard:panel"))

    def test_invalid_password(self):
        r = self.client.post(reverse("accounts:login"), {"email": "hr@test.example", "password": "wrong"})
        self.assertContains(r, "Invalid email or password")

    def test_inactive_user_cannot_login(self):
        self.int2.is_active = False
        self.int2.save()
        r = self.client.post(reverse("accounts:login"), {"email": "int2@test.example", "password": PASSWORD})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    @override_settings(LOGIN_RATE_LIMIT=3)
    def test_login_rate_limiting(self):
        for _ in range(3):
            self.client.post(reverse("accounts:login"), {"email": "hr@test.example", "password": "bad"})
        r = self.client.post(reverse("accounts:login"), {"email": "hr@test.example", "password": PASSWORD})
        self.assertContains(r, "Too many sign-in attempts")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_forgot_password_generic_response(self):
        with self.captureOnCommitCallbacks(execute=True):
            r1 = self.client.post(reverse("accounts:password_reset"), {"email": "hr@test.example"})
            r2 = self.client.post(reverse("accounts:password_reset"), {"email": "nobody@test.example"})
        self.assertRedirects(r1, reverse("accounts:password_reset_done"))
        self.assertRedirects(r2, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/accounts/reset/", mail.outbox[0].body)

    def test_logout_requires_post(self):
        self.login(self.hr)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.assertRedirects(self.client.post(reverse("accounts:logout")), reverse("accounts:login"))

    def test_password_strength_validation(self):
        from django.contrib.auth.password_validation import validate_password
        from django.core.exceptions import ValidationError
        with self.assertRaises(ValidationError):
            validate_password("alllowercaseletters")
        validate_password("G00d!Password#2026")
