from concurrent.futures import ThreadPoolExecutor
from datetime import time, timedelta
from io import StringIO
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.db import OperationalError, connections, connection
from django.test import TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.assessments import services as assessments
from apps.assessments.consolidation import consolidate
from apps.audit.models import AuditLog
from apps.candidates.models import CandidateApplication
from apps.evaluations.models import FeedbackRevision, InterviewFeedback
from apps.evaluations.services import get_or_create_feedback, save_feedback, reopen_feedback
from apps.interviews import progression as flow, services
from apps.interviews.models import InterviewAssignment, InterviewRound, InterviewSchedule, RoundDecision
from apps.notifications.models import EmailQueue, Notification
from apps.notifications.reminders import feedback_reminders
from apps.reports import services as reports
from apps.requisitions.models import JobRequisition

from .helpers import FlexCTestCase
from .test_reports import PDF_OK, PDF_INFO, pdf_text

R = flow.R


class ProgressionTests(FlexCTestCase):
    def start(self, count=3, minimum=1, authority="EITHER"):
        InterviewRound.objects.filter(pk=self.round1.pk).update(required_interviewers=minimum, approval_role=authority)
        for n in range(2, count + 1):
            self.req.rounds.create(sequence=n, name=f"Screening {n}", template_version=self.template.published_version)
        self.app = self.register()
        self.login(self.hr)
        self.assertEqual(self.states(), [R.READY] + [R.LOCKED] * (count - 1))

    def states(self):
        self.app.refresh_from_db()
        return list(self.app.stages.values_list("status", flat=True))

    def submit(self, assignment, rating=4, choice=None):
        fb = get_or_create_feedback(assignment)
        data = self.full_feedback(rating, choice or ("HIRE" if assignment.round.is_final else "NEXT"))
        ratings = self.ratings_for(fb, rating)
        optional = fb.template_version.competencies.filter(is_mandatory=False).first()
        ratings[optional.pk] = (None, True, "")
        errors = save_feedback(fb, data, ratings, assignment.interviewer, True)
        self.assertEqual(errors, {})

    def conduct(self, people=None, rating=4, choice=None):
        stage = flow.current(self.app)
        tasks = services.create_assignments(self.app, round_obj=stage.round, interviewers=people or [self.int1],
                                           due_at=timezone.now()+timedelta(days=2), user=self.hr)
        self.conducted(self.app, stage.round)
        for task in tasks:
            self.submit(task, rating, choice)
        self.assertEqual(flow.current(self.app).status, R.AWAITING_APPROVAL)
        return flow.current(self.app)

    def test_create_and_edit_configuration(self):
        self.login(self.hr)
        url = reverse("requisitions:create")
        self.assertContains(self.client.get(url), "Interview Process Configuration")
        data = {"title": "New role", "job_role": self.req.job_role_id, "customer": self.customer.pk,
                "min_experience_years": 0, "evaluation_template": self.template.pk, "positions": 1,
                "status": "OPEN", "rounds-INITIAL_FORMS": 0}
        for i in range(4):
            data.update({f"rounds-{i}-{k}": v for k, v in dict(sequence=i+1, name=f"Test {i}",
                         interview_type="Technical", required_interviewers=2, approval_role="HR",
                         template_version=self.template.published_version.pk, feedback_hours=48).items()})
        for count in (1, 4):
            data.update(total_rounds=count)
            data["rounds-TOTAL_FORMS"] = count
            response = self.client.post(url, data)
            self.assertEqual(response.status_code, 302, response.context and response.context["form"].errors)
            req = JobRequisition.objects.order_by("-id").first()
            self.assertEqual(req.rounds.count(), count)
            self.assertContains(self.client.get(response.url), "Technical")
        data["rounds-1-sequence"] = 1
        self.assertEqual(self.client.post(url, data).status_code, 200)
        app = self.register()
        self.client.post(reverse("requisitions:edit", args=[self.req.pk]), data)
        self.assertEqual(list(app.requisition.rounds.values_list("pk", flat=True)), [self.round1.pk])

    def test_missing_configuration(self):
        self.req.rounds.update(is_active=False)
        with self.assertRaises(ValidationError):
            self.register()
        self.assertFalse(CandidateApplication.objects.exists())

    def test_locked_round_direct_posts_and_stale_assignments(self):
        self.start()
        later = self.req.rounds.get(sequence=2)
        due = timezone.now()+timedelta(days=1)
        with self.assertRaises(ValidationError):
            services.create_assignments(self.app, round_obj=later, interviewers=[self.int1], user=self.hr, due_at=due)
        self.client.post(reverse("interviews:assign", args=[self.app.pk]),
                         {"interviewers": [self.int1.pk], "round": later.pk, "feedback_due_at": "2038-01-01T11:00"})
        self.assertFalse(self.app.assignments.exists())
        invalid = self.app.assignments.create(interviewer=self.int1, round=later, feedback_due_at=due)
        with self.assertRaises(ValidationError):
            services.schedule_interview(self.app, round_obj=later, user=self.hr, data={})
        with self.assertRaises(ValidationError):
            get_or_create_feedback(invalid)
        self.login(self.int1)
        self.client.post(reverse("evaluations:evaluate", args=[invalid.pk]), {"action": "submit"})
        self.assertFalse(InterviewFeedback.objects.exists())
        for name in ("interviews:assigned_detail", "interviews:assigned_resume"):
            self.assertEqual(self.client.get(reverse(name, args=[invalid.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("interviews:approvals")).status_code, 403)

    def test_evaluation_post_round_choices_and_no_get_writes(self):
        self.start()
        task = self.assign(self.app, [self.int1])[0]
        self.conducted(self.app)
        self.login(self.int1)
        url = reverse("evaluations:evaluate", args=[task.pk])
        response = self.client.get(url)
        self.assertContains(response, "Recommend Next Round")
        self.assertNotContains(response, "Strong Hire")
        self.assertFalse(InterviewFeedback.objects.exists())
        data = dict(self.full_feedback(), action="submit")
        for item in self.template.published_version.competencies.all():
            data[f"rating_{item.pk}"] = "4"
        self.assertEqual(self.client.post(url, data).status_code, 200)
        self.assertFalse(InterviewFeedback.objects.exists())
        data["recommendation"] = "NEXT"
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertEqual(self.states()[0], R.AWAITING_APPROVAL)

    def test_optional_hr_completion_opens_at_start(self):
        self.start()
        task = self.assign(self.app, [self.int1])[0]
        schedule = self.schedule(self.app, days=2)
        edit = reverse("interviews:edit_schedule", args=[schedule.pk])
        complete = reverse("interviews:complete_schedule", args=[schedule.pk])
        with patch("apps.interviews.models.timezone") as clock:
            clock.now.return_value = schedule.start_at - timedelta(seconds=1)
            response = self.client.post(complete, follow=True)
            self.assertRedirects(response, edit)
            self.assertContains(response, "at 10:00 Asia/Kolkata")
            self.assertContains(response, "w-100\" disabled")
            schedule.refresh_from_db()
            self.assertEqual(schedule.status, "SCHEDULED")
            clock.now.return_value = schedule.start_at
            self.assertNotContains(self.client.get(edit), "id=\"startNotice\"")
            self.assertRedirects(self.client.post(complete), reverse("interviews:calendar"))
            schedule.refresh_from_db()
            self.assertEqual(schedule.status, "COMPLETED")
            self.submit(task)
            self.assertEqual(self.states(), [R.AWAITING_APPROVAL, R.LOCKED, R.LOCKED])

    def test_pre_start_draft_can_be_submitted_at_start_without_hr(self):
        self.start()
        task = self.assign(self.app, [self.int1])[0]
        schedule = self.schedule(self.app, days=2)
        self.login(self.int1)
        url = reverse("evaluations:evaluate", args=[task.pk])
        data = dict(self.full_feedback(recommendation="NEXT"), action="submit")
        for item in self.template.published_version.competencies.all():
            data[f"rating_{item.pk}"] = "4"
        with patch("apps.interviews.models.timezone") as clock:
            clock.now.return_value = schedule.start_at - timedelta(seconds=1)
            response = self.client.post(url, data)
            self.assertContains(response, "Draft saved. This interview starts at 10:00")
            self.assertContains(response, "10:00–11:00 Asia/Kolkata")
            self.assertContains(self.client.get(reverse("interviews:my_assignments")), "10:00–11:00 Asia/Kolkata")
            fb = InterviewFeedback.objects.get(assignment=task)
            self.assertEqual(fb.status, "DRAFT")
            self.assertEqual(fb.key_strengths, data["key_strengths"])
            self.assertEqual(fb.ratings.filter(rating=4).count(), fb.template_version.competencies.count())
            self.assertFalse(AuditLog.objects.filter(action="feedback.submitted").exists())
            self.assertEqual(self.states(), [R.IN_PROGRESS, R.LOCKED, R.LOCKED])
            schedule.refresh_from_db()
            self.assertEqual(schedule.status, "SCHEDULED")
            clock.now.return_value = schedule.start_at
            response = self.client.post(url, data, follow=True)
            self.assertRedirects(response, reverse("evaluations:submitted", args=[fb.pk]))
            self.assertContains(response, "awaiting approval from HR or assigned Panel Lead")
            schedule.refresh_from_db()
            self.assertEqual((schedule.status, schedule.updated_by), ("COMPLETED", self.int1))
            self.assertEqual(self.states(), [R.AWAITING_APPROVAL, R.LOCKED, R.LOCKED])

    def test_panel_submissions_complete_schedule_once_and_require_review(self):
        self.start(minimum=2)
        first, second = self.assign(self.app)
        schedule = self.schedule(self.app, days=2)
        completed = AuditLog.objects.filter(action="interview.completed", object_id=str(schedule.pk))
        with patch("apps.interviews.models.timezone") as clock:
            clock.now.return_value = schedule.start_at + timedelta(minutes=1)
            fb = get_or_create_feedback(first)
            data = self.full_feedback(recommendation="NEXT")
            ratings = self.ratings_for(fb)
            save_feedback(fb, data, ratings, self.int1, submit=False)
            errors = save_feedback(fb, dict(data, key_strengths="short"), ratings, self.int1, submit=True)
            self.assertIn("key_strengths", errors)
            schedule.refresh_from_db()
            self.assertEqual(schedule.status, "SCHEDULED")
            self.assertFalse(completed.exists())
            self.submit(first)
            schedule.refresh_from_db()
            self.assertEqual(schedule.status, "COMPLETED")
            self.assertEqual(self.states(), [R.FEEDBACK_PENDING, R.LOCKED, R.LOCKED])
            self.login(self.int1)
            self.assertContains(self.client.get(reverse("evaluations:submitted", args=[fb.pk])),
                                "remaining interviewers")
            with self.assertRaises(ValidationError):
                self.approve_round(self.app)
            self.submit(second)
            self.assertEqual(completed.get().user, self.int1)
            self.assertEqual(self.states(), [R.AWAITING_APPROVAL, R.LOCKED, R.LOCKED])
            self.assertFalse(RoundDecision.objects.exists())
            self.approve_round(self.app)
            self.assertEqual(self.states(), [R.APPROVED, R.READY, R.LOCKED])

    def test_round_notification_rollback_and_rejection_confirmation(self):
        from django.db import transaction
        self.start()
        stage = self.conduct()
        url = reverse("interviews:review", args=[stage.pk])
        payload = {"revision": stage.revision, "status": "REJECTED", "justification": "Insufficient evidence"}
        self.assertContains(self.client.post(url, payload), "Check the confirmation box")
        self.assertFalse(stage.decisions.exists())
        before = Notification.objects.count(), EmailQueue.objects.count()
        with transaction.atomic():
            flow.decide(stage, self.hr, R.REJECTED, "Test rollback", confirm=True)
            transaction.set_rollback(True)
        self.assertEqual((Notification.objects.count(), EmailQueue.objects.count()), before)
        self.assertFalse(stage.decisions.exists())
        self.assertEqual(self.client.post(url, dict(payload, confirm="on")).status_code, 302)
        self.assertEqual(self.states()[0], R.REJECTED)

    def test_pinned_template_and_schedule_guards(self):
        from apps.evaluations.template_services import new_draft, publish
        self.start(minimum=2)
        stage = flow.current(self.app)
        version_id = stage.round.template_version_id
        publish(new_draft(self.template, self.hr), self.hr)
        self.assertNotEqual(version_id, self.template.published_version.pk)
        first = self.assign(self.app, [self.int1])[0]
        with self.assertRaises(ValidationError):
            self.schedule(self.app)
        self.assign(self.app, [self.int2])
        with self.assertRaises(ValidationError):
            self.schedule(self.app, days=-1)
        self.conducted(self.app)
        fb = get_or_create_feedback(first)
        self.assertEqual(fb.template_version_id, version_id)
        save_feedback(fb, {"key_strengths": "draft"}, {}, self.int1)
        with self.assertRaises(ValidationError):
            self.schedule(self.app)

    def test_multi_panel_permissions_duplicate_protection(self):
        self.start(minimum=2)
        first, second = self.assign(self.app)
        self.conducted(self.app)
        self.submit(first, choice="NO_NEXT")
        self.assertEqual(self.states(), [R.FEEDBACK_PENDING, R.LOCKED, R.LOCKED])
        with self.assertRaises(ValidationError):
            self.approve_round(self.app)
        self.submit(second)
        stage = flow.current(self.app)
        self.assertEqual(self.states(), [R.AWAITING_APPROVAL, R.LOCKED, R.LOCKED])
        with self.assertRaises(ValidationError):
            self.approve(self.app)
        for user in (self.hr_plain, self.int1, self.lead):
            with self.assertRaises(PermissionDenied):
                flow.decide(stage, user, R.APPROVED, "Decision")
        self.login(self.int1)
        url = reverse("interviews:review", args=[stage.pk])
        self.assertEqual(self.client.post(url, {}).status_code, 403)
        self.login(self.hr)
        self.assertContains(self.client.get(url), "Do Not Recommend Next Round")
        payload = dict(status=R.APPROVED, justification="Sufficient evidence", revision=stage.revision)
        self.assertEqual(self.client.post(url, payload).status_code, 302)
        self.client.post(url, payload)
        self.assertEqual(self.states(), [R.APPROVED, R.READY, R.LOCKED])
        self.assertEqual(stage.decisions.count(), 1)
        self.assertEqual(Notification.objects.filter(recipient=self.hr, title__contains="next round unlocked").count(), 1)
        self.assertTrue(AuditLog.objects.filter(action="round.unlocked", related_application_id=self.app.pk).exists())
        with self.assertRaises(ValidationError):
            reopen_feedback(InterviewFeedback.objects.first(), self.hr, "Invalid revision after approval")

    def test_panel_authority(self):
        self.start(authority="PANEL_LEAD")
        self.app.panel_lead = self.lead
        self.app.save()
        stage = self.conduct()
        with self.assertRaises(PermissionDenied):
            self.approve_round(self.app)
        flow.decide(stage, self.lead, R.APPROVED, "Panel agrees")

    def test_no_self_review(self):
        self.start()
        self.app.panel_lead = self.lead
        self.app.save()
        stage = self.conduct([self.lead])
        with self.assertRaises(PermissionDenied):
            flow.decide(stage, self.lead, R.APPROVED, "Self approval")

    def test_hold_clarification_reassessment_and_stale_review(self):
        self.start()
        stage = self.conduct([self.int1, self.int2])
        flow.decide(stage, self.hr, R.ON_HOLD, "Check scope")
        self.assertEqual(self.states(), [R.ON_HOLD, R.LOCKED, R.LOCKED])
        self.assertFalse(flow.eligible(self.app))
        flow.decide(flow.current(self.app), self.hr, R.AWAITING_APPROVAL, "Scope confirmed")
        with self.assertRaises(ValidationError):
            flow.decide(stage, self.hr, R.APPROVED, "Stale decision")
        task = self.app.assignments.get(interviewer=self.int1)
        flow.decide(flow.current(self.app), self.hr, R.CLARIFICATION, "PRIVATE", target=task.pk,
                    instructions="Please clarify your evidence.")
        self.assertEqual(FeedbackRevision.objects.count(), 1)
        self.assertEqual(InterviewFeedback.objects.get(assignment=task).reopen_reason, "Please clarify your evidence.")
        self.submit(task)
        self.assertEqual(self.states()[0], R.AWAITING_APPROVAL)
        flow.decide(flow.current(self.app), self.hr, R.REASSESSMENT, "Second attempt", instructions="Repeat exercise")
        self.assertEqual(self.states(), [R.REASSESSMENT, R.LOCKED, R.LOCKED])
        self.assertEqual(FeedbackRevision.objects.count(), 3)
        self.assertTrue(FeedbackRevision.objects.first().snapshot["schedule_id"])
        with self.assertRaises(ValidationError):
            get_or_create_feedback(task)
        self.conducted(self.app)
        for task in self.app.assignments.all():
            self.submit(task)
        self.assertEqual(self.app.schedules.count(), 2)
        self.assertEqual(self.states()[0], R.AWAITING_APPROVAL)

    def test_early_final_approval_via_view(self):
        self.start()
        stage = self.conduct()
        flow.decide(stage, self.hr, R.REJECTED, "Private reviewer note", confirm=True)
        payload = {"overall_technical": "3", "hands_on": "3", "communication": "4", "role_suitability": "3",
                   "approved_strengths": "Technical understanding", "approved_improvements": "Practical depth",
                   "recommendation": "HIRE", "customer_recommendation": "Additional practice recommended.",
                   "justification": "Evidence supports the terminal round decision.", "confirm": "on"}
        url = reverse("assessments:approve", args=[self.app.pk])
        self.assertEqual(self.client.post(url, payload).status_code, 200)
        payload["recommendation"] = "REJECT"
        self.assertEqual(self.client.post(url, payload).status_code, 302)
        preview = self.client.get(reverse("reports:preview", args=[self.app.pk, "customer"]))
        self.assertContains(preview, "Additional practice recommended.")
        self.assertNotContains(preview, "Private reviewer note")
        self.assertContains(preview, "Not Conducted")
        self.assertEqual(self.states()[0], R.REJECTED)

    def test_inactive_schedule_jobs_suppressed(self):
        from apps.notifications.services import process_job_id
        self.start()
        self.assign(self.app)
        sched = self.schedule(self.app)
        pending = EmailQueue.objects.filter(related_type="InterviewSchedule",
                                             template_key="interview_schedule_confirmation")
        self.assertEqual(pending.count(), 3)
        services.cancel(sched, "Unavailable", self.hr)
        for job in pending:
            self.assertFalse(process_job_id(job.pk))
        self.assertEqual(pending.filter(status="CANCELLED").count(), 3)

    def test_first_rejection_cancels_legacy_work(self):
        self.start()
        stage = self.conduct()
        later = self.req.rounds.get(sequence=2)
        sched = self.app.schedules.create(round=later, interview_date=timezone.localdate()+timedelta(days=1),
                                            start_time=time(12), end_time=time(13), mode="PHONE")
        task = self.app.assignments.create(round=later, schedule=sched, interviewer=self.int1,
                                           feedback_due_at=timezone.now()-timedelta(days=1))
        with self.assertRaises(ValidationError):
            flow.decide(stage, self.hr, R.REJECTED, "Insufficient evidence")
        flow.decide(stage, self.hr, R.REJECTED, "Insufficient evidence", confirm=True)
        self.assertEqual(self.states(), [R.REJECTED, R.NOT_CONDUCTED, R.NOT_CONDUCTED])
        sched.refresh_from_db()
        task.refresh_from_db()
        self.assertEqual(sched.status, "CANCELLED")
        self.assertFalse(task.is_active)
        self.assertEqual(feedback_reminders(), 0)
        with self.assertRaises(ValidationError):
            self.assign(self.app)

    @skipUnless(PDF_OK, PDF_INFO)
    def test_early_termination_score_and_pdfs(self):
        self.start(4)
        self.conduct(rating=4)
        self.approve_round(self.app)
        stage = self.conduct(rating=2)
        flow.decide(stage, self.hr, R.REJECTED, "PRIVATE_REJECTION", confirm=True, customer_summary="Public feedback")
        self.assertEqual(self.states(), [R.APPROVED, R.REJECTED, R.NOT_CONDUCTED, R.NOT_CONDUCTED])
        self.assertEqual(self.app.interview_status, "REJECTED")
        data = consolidate(self.app)
        self.assertEqual(data["weighted_overall"], 3)
        self.assertEqual(len(data["interviewers"]), 2)
        self.assertTrue(data["is_complete"])
        with self.assertRaises(reports.ReportError):
            reports.generate_report(self.app, "CUSTOMER", self.hr)
        self.approve(self.app, recommendation="REJECT")
        for kind in ("INTERNAL", "CUSTOMER"):
            report = reports.generate_report(self.app, kind, self.hr)
            reader, text = pdf_text(report)
            self.assertIn("Not Conducted", text)
            self.assertIn("Public feedback", text)
            self.assertIn("Fictional resume", reader.pages[-1].extract_text())
            self.assertEqual("PRIVATE_REJECTION" in text, kind == "INTERNAL")
            self.assertEqual("INTERNAL-SECRET-REMARK" in text, kind == "INTERNAL")
        with self.assertRaises(PermissionDenied):
            reports.deliver_report(report, recipient_email=self.customer.email, user=self.hr_plain,
                                   method="LINK", subject="Report", body="Summary")

    def test_success_and_screens(self):
        self.start()
        for n in range(3):
            stage = self.conduct()
            self.assertContains(self.client.get(reverse("interviews:review", args=[stage.pk])),
                                "Approve Final Round" if n == 2 else "Approve and Proceed")
            self.approve_round(self.app)
        self.assertEqual(self.states(), [R.APPROVED]*3)
        self.assertEqual(self.app.interview_status, "COMPLETED")
        self.assertTrue(flow.eligible(self.app))
        for name in ("interviews:approvals", "interviews:feedback_tracking", "interviews:calendar", "dashboard:hr",
                     "analytics:dashboard", "candidates:list", "reports:dashboard"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        for name in ("assessments:consolidated", "assessments:approve", "candidates:detail", "reports:application"):
            self.assertEqual(self.client.get(reverse(name, args=[self.app.pk])).status_code, 200, name)
        self.approve(self.app)

    @override_settings(DEBUG=True)
    def test_seed_is_idempotent(self):
        call_command("seed_demo", stdout=StringIO())
        user = User.objects.get(email="hr@flexc.example")
        original = user.password
        decisions = RoundDecision.objects.count()
        call_command("seed_demo", stdout=StringIO())
        user.refresh_from_db()
        self.assertEqual(user.password, original)
        self.assertFalse(EmailQueue.objects.exists())
        self.assertEqual(decisions, RoundDecision.objects.count())
        apps = CandidateApplication.objects.filter(candidate__email__startswith="progression.").order_by("candidate__email")
        self.assertEqual(list(apps.values_list("interview_status", flat=True)),
                         ["ACTIVE", "REJECTED", "COMPLETED", "ACTIVE", "ACTIVE", "ACTIVE"])
        self.assertEqual([flow.current(a).status for a in apps if a.interview_status == "ACTIVE"],
                         [R.READY, R.AWAITING_APPROVAL, R.ON_HOLD, R.FEEDBACK_PENDING])


@override_settings(EMAIL_QUEUE_SEND_IMMEDIATELY=False)
class ConcurrentReviewTests(TransactionTestCase):
    def test_competing_decisions(self):
        FlexCTestCase.setUpTestData.__func__(type(self))
        fixture = FlexCTestCase()
        for key in ("req", "hr", "round1", "int1", "int2"):
            setattr(fixture, key, getattr(self, key))
        app = fixture.register()
        fixture.assign(app)
        fixture.submit_all(app)
        stage = flow.current(app)
        barrier = Barrier(2)

        def decide(status):
            try:
                barrier.wait(timeout=10)
                flow.decide(stage, self.hr, status, "Concurrent reviewer", confirm=True)
                return True
            except ValidationError:
                return False
            except OperationalError as exc:
                if connection.vendor == "sqlite" and "locked" in str(exc):
                    return False
                raise
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            self.assertEqual(sum(executor.map(decide, [R.REJECTED, R.APPROVED])), 1)
        self.assertEqual(stage.decisions.count(), 1)
        self.assertEqual(app.assessments.count(), 1)
