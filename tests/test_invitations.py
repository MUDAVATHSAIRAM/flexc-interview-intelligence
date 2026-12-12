import re
from datetime import timedelta

from django.core import mail
from django.urls import reverse
from django.utils import timezone

from apps.core.tokens import hash_token
from apps.invitations import services
from apps.invitations.models import CandidateInvitation

from .helpers import FlexCTestCase, pdf_file


def link_token(body):
    return re.search(r"/invitations/register/([A-Za-z0-9_\-]+)/", body).group(1)


class InvitationTests(FlexCTestCase):
    def form_data(self, **extra):
        data = {"full_name": "Invited Person", "phone": "+91 98765 43210", "total_experience_years": "6",
                "relevant_experience_years": "4", "technical_skills": "Python, ADK", "privacy_consent": "on",
                "resume": pdf_file()}
        data.update(extra)
        return data

    def test_hr_invites_candidate_and_email_sent(self):
        self.login(self.hr)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.post(reverse("invitations:invite_candidate"),
                                 {"email": "new@cand.example", "requisition": self.req.pk, "validity_hours": 48})
        self.assertRedirects(r, reverse("invitations:candidate_list"))
        inv = CandidateInvitation.objects.get(email="new@cand.example")
        self.assertEqual(inv.status, "SENT")
        self.assertEqual(len(mail.outbox), 1)
        token = link_token(mail.outbox[0].body)
        self.assertEqual(inv.token_hash, hash_token(token))
        self.assertNotIn(token, inv.token_hash)
        self.assertEqual(inv.application.status, "INVITED")

    def test_token_not_stored_raw_and_redacted_after_send(self):
        from apps.notifications.models import EmailQueue
        with self.captureOnCommitCallbacks(execute=True):
            inv, raw = services.create_candidate_invitation(requisition=self.req, email="x@cand.example", hours=24,
                                                            user=self.hr)
        self.assertFalse(CandidateInvitation.objects.filter(token_hash=raw).exists())
        job = EmailQueue.objects.get(template_key="candidate_invitation")
        self.assertNotIn(raw, job.body_text)

    def test_get_does_not_consume_token(self):
        inv, raw = services.create_candidate_invitation(requisition=self.req, email="g@cand.example", hours=24, user=self.hr)
        for _ in range(3):
            self.assertEqual(self.client.get(reverse("invitations:register", args=[raw])).status_code, 200)
        inv.refresh_from_db()
        self.assertTrue(inv.is_usable)
        self.assertEqual(inv.application.status, "REGISTRATION_PENDING")

    def test_expired_invitation_rejected(self):
        inv, raw = services.create_candidate_invitation(requisition=self.req, email="e@cand.example", hours=24, user=self.hr)
        CandidateInvitation.objects.filter(pk=inv.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        r = self.client.get(reverse("invitations:register", args=[raw]))
        self.assertEqual(r.status_code, 410)
        r = self.client.post(reverse("invitations:register", args=[raw]), self.form_data())
        self.assertEqual(r.status_code, 410)
        self.assertEqual(services.expire_invitations(), 1)
        inv.refresh_from_db()
        self.assertEqual(inv.status, "EXPIRED")
        self.assertEqual(inv.application.status, "INVITATION_EXPIRED")

    def test_revoked_invitation_rejected(self):
        inv, raw = services.create_candidate_invitation(requisition=self.req, email="r@cand.example", hours=24, user=self.hr)
        self.login(self.hr)
        self.client.post(reverse("invitations:candidate_revoke", args=[inv.pk]))
        self.client.logout()
        inv.refresh_from_db()
        self.assertEqual(inv.status, "REVOKED")
        self.assertEqual(self.client.get(reverse("invitations:register", args=[raw])).status_code, 410)

    def test_resend_invalidates_previous_link(self):
        inv, raw = services.create_candidate_invitation(requisition=self.req, email="s@cand.example", hours=24, user=self.hr)
        new, raw2 = services.resend_candidate_invitation(inv, self.hr)
        self.assertEqual(self.client.get(reverse("invitations:register", args=[raw])).status_code, 410)
        self.assertEqual(self.client.get(reverse("invitations:register", args=[raw2])).status_code, 200)
        inv.refresh_from_db()
        self.assertEqual(inv.replaced_by_id, new.pk)

    def test_single_use_enforcement(self):
        inv, raw = services.create_candidate_invitation(requisition=self.req, email="u@cand.example", hours=24, user=self.hr)
        r = self.client.post(reverse("invitations:register", args=[raw]), self.form_data())
        self.assertRedirects(r, reverse("invitations:register_success"))
        inv.refresh_from_db()
        self.assertEqual(inv.status, "USED")
        r = self.client.post(reverse("invitations:register", args=[raw]), self.form_data(resume=pdf_file()))
        self.assertEqual(r.status_code, 410)
        self.assertEqual(self.client.get(reverse("invitations:register", args=[raw])).status_code, 410)

    def test_invalid_token(self):
        r = self.client.get(reverse("invitations:register", args=["not-a-real-token"]))
        self.assertEqual(r.status_code, 410)
        self.assertContains(r, "contact the FlexC HR team", status_code=410)

    def test_cannot_invite_already_registered(self):
        self.register(email="dup@cand.example")
        with self.assertRaises(services.InvitationError):
            services.create_candidate_invitation(requisition=self.req, email="dup@cand.example", hours=24, user=self.hr)

    def test_interviewer_invitation_and_activation(self):
        self.login(self.hr)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("invitations:invite_interviewer"),
                             {"email": "newint@test.example", "role": "INTERVIEWER", "designation": "Engineer",
                              "expertise": "RAG", "validity_hours": 48})
        from apps.accounts.models import User
        user = User.objects.get(email="newint@test.example")
        self.assertFalse(user.is_active)
        raw = re.search(r"/accounts/activate/([A-Za-z0-9_\-]+)/", mail.outbox[-1].body).group(1)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("accounts:activate", args=[raw])).status_code, 200)
        r = self.client.post(reverse("accounts:activate", args=[raw]), {
            "first_name": "New", "last_name": "Interviewer", "designation": "Engineer", "expertise": "RAG, ADK",
            "password1": "Activ8!Password", "password2": "Activ8!Password"})
        self.assertContains(r, "Your account is active")
        user.refresh_from_db()
        self.assertTrue(user.is_active and user.check_password("Activ8!Password"))
        self.assertEqual(self.client.get(reverse("accounts:activate", args=[raw])).status_code, 410)

    def test_employee_domain_restriction(self):
        from apps.core.models import ApplicationSettings
        cfg = ApplicationSettings.load()
        cfg.allowed_email_domains = "flexc.example"
        cfg.save()
        self.login(self.hr)
        r = self.client.post(reverse("invitations:invite_interviewer"),
                             {"email": "outsider@gmail.example", "role": "INTERVIEWER", "validity_hours": 48})
        self.assertContains(r, "Only employee emails")
