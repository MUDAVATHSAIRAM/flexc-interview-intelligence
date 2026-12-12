from django.urls import reverse

from apps.core.validators import validate_employee_domain

from .helpers import PASSWORD, FlexCTestCase


class InterviewerManagementTests(FlexCTestCase):
    def test_deactivate_preserves_history_and_blocks_login(self):
        app = self.register()
        self.assign(app, [self.int1])
        self.login(self.hr)
        self.client.post(reverse("interviewers:toggle", args=[self.int1.pk]))
        self.int1.refresh_from_db()
        self.assertFalse(self.int1.is_active)
        self.assertEqual(self.int1.assignments.count(), 1)
        self.client.logout()
        self.assertFalse(self.client.login(username="int1@test.example", password=PASSWORD))

    def test_inactive_interviewer_cannot_get_assignments(self):
        from django.core.exceptions import ValidationError
        app = self.register()
        self.int2.is_active = False
        self.int2.save()
        with self.assertRaises(ValidationError):
            self.assign(app, [self.int2])

    def test_reactivate(self):
        self.int1.is_active = False
        self.int1.save()
        self.login(self.hr)
        self.client.post(reverse("interviewers:toggle", args=[self.int1.pk]))
        self.int1.refresh_from_db()
        self.assertTrue(self.int1.is_active)

    def test_edit_expertise(self):
        self.login(self.hr)
        self.client.post(reverse("interviewers:edit", args=[self.int1.pk]), {
            "first_name": "Ann", "last_name": "Lee", "role": "INTERVIEWER", "designation": "Lead",
            "phone": "", "expertise": "Google ADK, RAG & Vector Search", "max_weekly_interviews": 5})
        self.assertEqual(sorted(self.int1.expertise.values_list("skill", flat=True)), ["Google ADK", "RAG & Vector Search"])

    def test_resend_interviewer_invitation(self):
        from apps.invitations import services
        inv, raw = services.create_interviewer_invitation(email="pending@test.example", user=self.hr)
        self.login(self.hr)
        self.client.post(reverse("invitations:interviewer_resend", args=[inv.user_id]))
        inv.refresh_from_db()
        self.assertEqual(inv.status, "REVOKED")
        self.assertEqual(self.client.get(reverse("accounts:activate", args=[raw])).status_code, 410)

    def test_workload_listing(self):
        app = self.register()
        self.assign(app, [self.int1])
        self.login(self.hr)
        r = self.client.get(reverse("interviewers:list"))
        self.assertContains(r, "int1@test.example")
        r = self.client.get(reverse("interviewers:detail", args=[self.int1.pk]))
        self.assertContains(r, "Test Candidate")
