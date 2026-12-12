"""Shared fixtures for the automated test-suite (fictional data only)."""
from datetime import time, timedelta
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User, get_or_create_profile
from apps.core.pdfgen import simple_pdf

PASSWORD = "Str0ng!Passw0rd"


def pdf_file(name="resume.pdf", text="Fictional resume"):
    return SimpleUploadedFile(name, simple_pdf([text]), content_type="application/pdf")


def make_user(email, role, approve=False, active=True, **extra):
    user = User.objects.create_user(email=email, password=PASSWORD, role=role, first_name=email.split("@")[0].title(),
                                    can_approve_assessments=approve, is_active=active, **extra)
    get_or_create_profile(user)
    return user


class FlexCTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        from apps.customers.models import Customer
        from apps.evaluations.models import EvaluationTemplate
        from apps.evaluations.template_services import load_initial_templates
        from apps.interviews.models import InterviewRound
        from apps.requisitions.models import JobRequisition, JobRole

        load_initial_templates()
        cls.admin = make_user("admin@test.example", "ADMIN", approve=True, is_staff=True)
        cls.hr = make_user("hr@test.example", "HR", approve=True, can_authorize_delivery=True, can_manage_templates=True)
        cls.hr_plain = make_user("hr2@test.example", "HR")
        cls.lead = make_user("lead@test.example", "PANEL_LEAD", approve=True)
        cls.int1 = make_user("int1@test.example", "INTERVIEWER")
        cls.int2 = make_user("int2@test.example", "INTERVIEWER")
        cls.customer = Customer.objects.create(name="Test Customer", contact_person="Pat Doe", email="pat@customer.example")
        role = JobRole.objects.get(name="Agentic AI Engineer")
        cls.template = EvaluationTemplate.objects.get(job_role=role)
        cls.req = JobRequisition.objects.create(customer=cls.customer, job_role=role, title="Agentic AI Engineer",
                                                evaluation_template=cls.template, required_skills="Google ADK, RAG")
        cls.round1 = InterviewRound.objects.create(requisition=cls.req, name="Technical Round 1", sequence=1)

    # -------------------------------------------------------------- helpers
    def login(self, user):
        self.client.force_login(user)

    def register(self, email="cand@test.example", name="Test Candidate"):
        from apps.candidates.services import register_candidate
        data = {"email": email, "full_name": name, "phone": "+91 99999 00000", "total_experience_years": Decimal("5"),
                "relevant_experience_years": Decimal("3"), "technical_skills": "Python, RAG"}
        return register_candidate(data=data, requisition=self.req, resume_file=pdf_file(), user=self.hr, method="MANUAL")

    def assign(self, app, interviewers=None, due=None):
        from apps.interviews.services import create_assignments
        return create_assignments(app, round_obj=self.round1, interviewers=interviewers or [self.int1, self.int2],
                                  due_at=due or timezone.now() + timedelta(days=2), user=self.hr)

    def schedule(self, app, days=1):
        from apps.interviews.services import schedule_interview
        return schedule_interview(app, round_obj=self.round1, user=self.hr, data={
            "interview_date": (timezone.now() + timedelta(days=days)).date(), "start_time": time(10, 0),
            "end_time": time(11, 0), "time_zone": "Asia/Kolkata", "mode": "VIDEO",
            "meeting_link": "https://meet.example.com/x", "location": "", "notify_candidate": True,
            "notify_interviewers": True})

    def conducted(self, app, rnd=None):
        from apps.interviews.services import schedule_interview, mark_completed
        from apps.interviews.models import InterviewSchedule
        rnd = rnd or self.round1
        if app.schedules.filter(round=rnd, status="COMPLETED", assignments__is_active=True).exists():
            return
        schedule = schedule_interview(app, round_obj=rnd, user=self.hr, data={
            "interview_date": timezone.localdate() + timedelta(days=1), "start_time": time(10),
            "end_time": time(11), "time_zone": "Asia/Kolkata", "mode": "PHONE",
            "notify_candidate": False, "notify_interviewers": False})
        InterviewSchedule.objects.filter(pk=schedule.pk).update(interview_date=timezone.localdate() - timedelta(days=1))
        mark_completed(schedule, self.hr)

    def full_feedback(self, rating=4, recommendation="HIRE"):
        return {"overall_technical": rating, "hands_on": rating, "communication": rating, "role_suitability": rating,
                "communication_assessment": "Explains design decisions clearly.",
                "practical_observations": "Implemented the sample exercise.",
                "key_strengths": "Strong agent design skills shown.", "technical_gaps": "Limited production monitoring.",
                "questions_asked": "Multi-agent orchestration and RAG design.",
                "supporting_evidence": "Built a working demo during the session.",
                "decision_reason": "Meets the technical bar comfortably.",
                "customer_recommendation": "Recommended for the role with support.",
                "recommendation_justification": "Consistent, evidence-backed answers.",
                "recommendation": recommendation, "internal_comments": "INTERNAL-SECRET-REMARK"}

    def ratings_for(self, feedback, value=4, na_optional=False, overrides=None):
        result = {}
        for tc in feedback.template_version.competencies.all():
            v = None if (na_optional and not tc.is_mandatory) else value
            if overrides and tc.competency.name in overrides:
                v = overrides[tc.competency.name]
            result[tc.pk] = (v, v is None, "Evidence remark long enough for validation.")
        return result

    def submit_all(self, app, values=(4, 4), overrides=None):
        from apps.evaluations.services import get_or_create_feedback, save_feedback
        self.conducted(app)
        for a, v in zip(app.assignments.filter(is_active=True).order_by("id"), values):
            fb = get_or_create_feedback(a)
            errors = save_feedback(fb, self.full_feedback(v), self.ratings_for(fb, v, overrides=overrides if v == values[-1] else None),
                                   a.interviewer, submit=True)
            assert not errors, errors

    def approve_round(self, app, user=None):
        from apps.interviews.progression import decide, R
        return decide(app.stages.get(finished_at=None, opened_at__isnull=False), user or self.hr,
                      R.APPROVED, "All mandatory competency evidence reviewed.")

    def approve(self, app, user=None, recommendation="HIRE"):
        from apps.assessments import services
        return services.approve(services.get_current(app), user or self.hr, {
            "overall_technical": Decimal("4.0"), "hands_on": Decimal("4.0"), "communication": Decimal("4.0"),
            "role_suitability": Decimal("4.0"), "profile_summary": "APPROVED-SUMMARY",
            "approved_strengths": "APPROVED-STRENGTH", "approved_improvements": "APPROVED-GAP",
            "recommendation": recommendation, "justification": "Both interviewers recommend hire; consistent ratings.",
            "customer_recommendation": "We recommend proceeding."})

    def approved_application(self):
        app = self.register()
        self.assign(app)
        self.submit_all(app)
        self.approve_round(app)
        self.approve(app)
        app.refresh_from_db()
        return app
