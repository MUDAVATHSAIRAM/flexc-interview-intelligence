from datetime import timedelta

from django.core import mail
from django.urls import reverse
from django.utils import timezone

from apps.interviews.models import InterviewAssignment

from .helpers import FlexCTestCase


class AssignmentTests(FlexCTestCase):
    def test_assign_multiple_interviewers_via_view(self):
        app = self.register()
        self.login(self.hr)
        due = (timezone.localtime() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.post(reverse("interviews:assign", args=[app.pk]),
                                 {"round": self.round1.pk, "interviewers": [self.int1.pk, self.int2.pk], "feedback_due_at": due})
        self.assertRedirects(r, reverse("interviews:schedule", args=[app.pk]))
        self.assertEqual(app.assignments.count(), 2)
        app.refresh_from_db()
        self.assertEqual(app.status, "INTERVIEW_ASSIGNED")
        self.assertTrue(any("New interview assignment" in m.subject for m in mail.outbox))

    def test_duplicate_assignment_ignored(self):
        app = self.register()
        self.assign(app, [self.int1])
        self.assign(app, [self.int1])
        self.assertEqual(app.assignments.filter(is_active=True).count(), 1)

    def test_schedule_and_status(self):
        app = self.register()
        self.assign(app)
        with self.captureOnCommitCallbacks(execute=True):
            sched = self.schedule(app)
        app.refresh_from_db()
        self.assertEqual(app.status, "INTERVIEW_SCHEDULED")
        self.assertEqual(InterviewAssignment.objects.filter(schedule=sched).count(), 2)
        self.assertTrue(any("Interview scheduled" in m.subject for m in mail.outbox))

    def test_reschedule_and_cancel(self):
        from apps.interviews import services
        app = self.register()
        self.assign(app)
        sched = self.schedule(app)
        data = {"interview_date": sched.interview_date + timedelta(days=1), "start_time": sched.start_time,
                "end_time": sched.end_time, "time_zone": "Asia/Kolkata", "mode": "PHONE", "meeting_link": "",
                "location": "", "notify_candidate": False, "notify_interviewers": True}
        services.reschedule(sched, data, self.hr)
        sched.refresh_from_db()
        self.assertEqual(sched.reschedule_count, 1)
        services.cancel(sched, "Candidate unavailable", self.hr)
        app.refresh_from_db()
        self.assertEqual(app.status, "INTERVIEW_CANCELLED")

    def test_cannot_assign_unregistered_candidate(self):
        from django.core.exceptions import ValidationError

        from apps.invitations import services
        inv, _ = services.create_candidate_invitation(requisition=self.req, email="pend@cand.example", hours=24, user=self.hr)
        with self.assertRaises(ValidationError):
            self.assign(inv.application)

    def test_reassign_pending_interview(self):
        from apps.accounts.models import User
        from apps.interviews import services
        app = self.register()
        a = self.assign(app, [self.int1])[0]
        int3 = User.objects.create_user(email="int3@test.example", password="x", role="INTERVIEWER")
        new = services.reassign(a, int3, self.hr, "Conflict")
        a.refresh_from_db()
        self.assertFalse(a.is_active)
        self.assertEqual(new.interviewer, int3)
        self.assertEqual(new.reassigned_from_id, a.pk)

    def test_recommendations_rank_skill_match(self):
        from apps.accounts.services import set_expertise
        from apps.interviews.services import recommend_interviewers
        set_expertise(self.int2, "Google ADK, RAG")
        app = self.register()
        top = recommend_interviewers(app)[0]
        self.assertEqual(top["user"], self.int2)
