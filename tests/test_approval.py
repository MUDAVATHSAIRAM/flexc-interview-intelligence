from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.urls import reverse

from apps.assessments import services
from apps.candidates import workflow

from .helpers import FlexCTestCase


class ApprovalTests(FlexCTestCase):
    def test_cannot_approve_before_all_feedback(self):
        app = self.register()
        self.assign(app)
        with self.assertRaises(ValidationError):
            self.approve(app)

    def test_user_without_flag_cannot_approve(self):
        app = self.register()
        self.assign(app)
        self.submit_all(app)
        self.approve_round(app)
        with self.assertRaises(PermissionDenied):
            self.approve(app, user=self.hr_plain)
        self.login(self.hr_plain)
        self.assertEqual(self.client.get(reverse("assessments:approve", args=[app.pk])).status_code, 403)

    def test_panel_lead_approves_only_own_panel(self):
        app = self.register()
        self.assign(app)
        self.submit_all(app)
        self.approve_round(app)
        with self.assertRaises(PermissionDenied):
            self.approve(app, user=self.lead)
        type(app).objects.filter(pk=app.pk).update(panel_lead=self.lead)
        app.refresh_from_db()
        self.approve(app, user=self.lead)
        app.refresh_from_db()
        self.assertEqual(app.status, "APPROVED")

    def test_approval_via_view_requires_justification_and_confirmation(self):
        app = self.register()
        self.assign(app)
        self.submit_all(app)
        self.approve_round(app)
        self.login(self.hr)
        base = {"overall_technical": "4", "hands_on": "4", "communication": "4", "role_suitability": "4",
                "approved_strengths": "S", "approved_improvements": "I", "recommendation": "HIRE",
                "customer_recommendation": "Proceed", "justification": "short"}
        r = self.client.post(reverse("assessments:approve", args=[app.pk]), base)
        self.assertContains(r, "justification of at least 20")
        base.update(justification="A sufficiently detailed human justification.", confirm="on")
        r = self.client.post(reverse("assessments:approve", args=[app.pk]), base)
        self.assertRedirects(r, reverse("reports:application", args=[app.pk]))
        a = app.assessments.get(is_current=True)
        self.assertEqual(a.status, "APPROVED")
        self.assertEqual(a.approved_snapshot["final"]["recommendation"], "HIRE")

    def test_approved_assessment_cannot_be_silently_modified(self):
        app = self.approved_application()
        current = app.assessments.get(is_current=True)
        with self.assertRaises(ValidationError):
            services.approve(current, self.hr, {"overall_technical": Decimal("1"), "hands_on": Decimal("1"),
                                                "communication": Decimal("1"), "role_suitability": Decimal("1"),
                                                "approved_strengths": "x", "approved_improvements": "x",
                                                "recommendation": "REJECT", "justification": "x" * 30,
                                                "customer_recommendation": "x"})

    def test_reopen_invalidates_approval(self):
        app = self.approved_application()
        old = app.assessments.get(is_current=True)
        new = services.reopen_assessment(old, self.hr, "Customer asked for re-evaluation")
        old.refresh_from_db()
        self.assertEqual(old.status, "INVALIDATED")
        self.assertFalse(old.approvals.filter(is_valid=True).exists())
        self.assertEqual(new.version, old.version + 1)
        app.refresh_from_db()
        self.assertEqual(app.status, "AWAITING_APPROVAL")

    def test_invalid_workflow_transitions(self):
        app = self.register()
        with self.assertRaises(workflow.InvalidTransition):
            workflow.transition(app, "REPORT_DELIVERED", self.hr)
        with self.assertRaises(workflow.InvalidTransition):
            workflow.transition(app, "APPROVED", self.hr)
        workflow.transition(app, "WITHDRAWN", self.hr)
        with self.assertRaises(workflow.InvalidTransition):
            workflow.transition(app, "REGISTERED", self.hr)

    def test_status_change_recorded_in_activity(self):
        from apps.audit.models import AuditLog
        app = self.register()
        workflow.transition(app, "ON_HOLD", self.hr, "Paused")
        self.assertTrue(AuditLog.objects.filter(action="candidate.status_changed", related_application_id=app.pk).exists())
        workflow.transition(app, "REGISTERED", self.hr)
