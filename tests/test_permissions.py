from django.urls import reverse

from .helpers import FlexCTestCase


class PermissionTests(FlexCTestCase):
    def test_anonymous_redirected_to_login(self):
        r = self.client.get(reverse("candidates:list"))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("accounts:login"), r["Location"])

    def test_interviewer_cannot_access_hr_screens(self):
        self.login(self.int1)
        for name in ["dashboard:hr", "candidates:list", "customers:list", "requisitions:list", "reports:dashboard",
                     "interviewers:list", "audit:list", "core:system"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)

    def test_hr_cannot_access_system_admin(self):
        self.login(self.hr)
        self.assertEqual(self.client.get(reverse("core:system")).status_code, 403)
        self.assertEqual(self.client.get(reverse("notifications:email")).status_code, 403)

    def test_admin_can_access_system_admin(self):
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse("core:system")).status_code, 200)

    def test_object_level_interviewer_sees_only_assigned(self):
        app = self.register()
        other = self.register(email="other@test.example", name="Other Person")
        self.assign(app, [self.int1])
        self.assign(other, [self.int2])
        self.login(self.int1)
        r = self.client.get(reverse("interviews:my_assignments"))
        self.assertContains(r, "Test Candidate")
        self.assertNotContains(r, "Other Person")
        foreign = other.assignments.first()
        self.assertEqual(self.client.get(reverse("interviews:assigned_detail", args=[foreign.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("interviews:assigned_resume", args=[foreign.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("candidates:detail", args=[app.pk])).status_code, 403)

    def test_panel_lead_limited_to_led_applications(self):
        app = self.register()
        self.login(self.lead)
        self.assertEqual(self.client.get(reverse("assessments:consolidated", args=[app.pk])).status_code, 403)
        type(app).objects.filter(pk=app.pk).update(panel_lead=self.lead)
        self.assertEqual(self.client.get(reverse("assessments:consolidated", args=[app.pk])).status_code, 200)

    def test_resume_not_publicly_reachable(self):
        app = self.register()
        resume = app.current_resume
        self.assertEqual(self.client.get(reverse("candidates:resume", args=[app.pk, resume.pk])).status_code, 302)
        self.login(self.hr)
        r = self.client.get(reverse("candidates:resume", args=[app.pk, resume.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/pdf")

    def test_csv_export_permission(self):
        self.login(self.hr_plain)
        self.assertEqual(self.client.get(reverse("candidates:export")).status_code, 403)
        self.login(self.hr)
        self.assertEqual(self.client.get(reverse("candidates:export")).status_code, 200)
