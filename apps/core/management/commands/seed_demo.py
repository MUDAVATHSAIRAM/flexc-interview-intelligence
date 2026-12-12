"""Create fictional, development-only demo data. Idempotent: safe to run repeatedly.

Usage:  python manage.py seed_demo
Password for all demo users comes from DEMO_PASSWORD (or a secure random one is generated
and printed once). Refuses to run when DEBUG is False unless --allow-production is given.
"""
import os
import secrets
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

DOMAIN = "flexc.example"
PEOPLE = {
    "admin": ("admin@" + DOMAIN, "Asha", "Admin", "ADMIN", "System Administrator"),
    "hr": ("hr@" + DOMAIN, "Priya", "Raman", "HR", "HR Manager"),
    "lead": ("panel.lead@" + DOMAIN, "Vikram", "Iyer", "PANEL_LEAD", "Principal AI Architect"),
    "int1": ("ananya.rao@" + DOMAIN, "Ananya", "Rao", "INTERVIEWER", "Senior AI Engineer"),
    "int2": ("rahul.mehta@" + DOMAIN, "Rahul", "Mehta", "INTERVIEWER", "Cloud Solutions Lead"),
    "int3": ("sara.thomas@" + DOMAIN, "Sara", "Thomas", "INTERVIEWER", "ML Platform Engineer"),
}
EXPERTISE = {
    "lead": "Solution architecture, Google Cloud Platform, Agentic AI concepts, Vertex AI / Gemini",
    "int1": "Google ADK, Agentic AI concepts, RAG & Vector Search, Evaluation & testing",
    "int2": "Google Cloud Platform, Google deployment, Production readiness, Integration",
    "int3": "Vertex AI / Gemini, RAG & Vector Search, Evaluation & testing, Python",
}
CANDIDATES = [  # fictional people only
    ("Arjun Nair", "arjun.nair", "INVITED"),
    ("Meera Pillai", "meera.pillai", "INVITED"),
    ("Kabir Singh", "kabir.singh", "REGISTERED_INVITE"),
    ("Divya Menon", "divya.menon", "REGISTERED"),
    ("Rohan Gupta", "rohan.gupta", "ASSIGNED"),
    ("Neha Kulkarni", "neha.kulkarni", "SCHEDULED"),
    ("Siddharth Rao", "siddharth.rao", "IN_PROGRESS"),
    ("Lakshmi Iyer", "lakshmi.iyer", "AWAITING"),
    ("Aditya Verma", "aditya.verma", "APPROVED"),
    ("Pooja Shah", "pooja.shah", "APPROVED"),
    ("Karthik Reddy", "karthik.reddy", "OVERDUE"),
    ("Fatima Khan", "fatima.khan", "ON_HOLD"),
    ("Imran Qureshi", "imran.qureshi", "EXPIRED"),
]


class Command(BaseCommand):
    help = "Seed fictional development-only demo data (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument("--allow-production", action="store_true")

    def handle(self, *args, **opts):
        if not settings.DEBUG and not opts["allow_production"]:
            raise CommandError("Refusing to seed demo data with DEBUG=False (production). Use --allow-production "
                               "only on a disposable test server.")
        password = os.environ.get("DEMO_PASSWORD")
        generated = False
        if not password:
            password = "Demo-" + secrets.token_urlsafe(9) + "9!"
            generated = True
        call_command("load_initial_templates")
        from apps.notifications.services import seeding
        token = seeding.set(True)
        try:
            with transaction.atomic():
                users = self._users(password)
                customers, reqs = self._customers_and_reqs(users["hr"])
                created = self._candidates(users, reqs)
                created += self._scenarios(users, reqs[0])
        finally:
            seeding.reset(token)
        self.stdout.write(self.style.SUCCESS(f"Demo data ready ({created} new candidate applications)."))
        self.stdout.write("Demo accounts (fictional):")
        for key, (email, *_rest) in PEOPLE.items():
            self.stdout.write(f"  {key:6} {email}")
        if generated:
            self.stdout.write(self.style.WARNING(f"Generated demo password (shown once): {password}"))
            self.stdout.write("Set DEMO_PASSWORD in .env to choose your own; existing users keep their password.")
        else:
            self.stdout.write("Password: value of DEMO_PASSWORD (applies to newly created demo users).")

    # ------------------------------------------------------------------ users
    def _users(self, password):
        from apps.accounts.models import User, get_or_create_profile
        from apps.accounts.services import set_expertise

        users = {}
        for key, (email, first, last, role, designation) in PEOPLE.items():
            user, created = User.objects.get_or_create(email=email, defaults={
                "first_name": first, "last_name": last, "role": role})
            if created:
                user.set_password(password)
                user.can_approve_assessments = role in ("ADMIN", "HR", "PANEL_LEAD")
                user.can_manage_templates = role in ("ADMIN", "HR")
                user.can_authorize_delivery = role in ("ADMIN", "HR")
                user.is_staff = role == "ADMIN"
                user.is_superuser = role == "ADMIN"
                user.save()
            profile = get_or_create_profile(user)
            if not profile.designation:
                profile.designation = designation
                profile.save()
            if key in EXPERTISE and not user.expertise.exists():
                set_expertise(user, EXPERTISE[key])
            users[key] = user
        return users

    # ------------------------------------------------------------------ customers & requisitions
    def _customers_and_reqs(self, hr):
        from apps.customers.models import Customer, CustomerContact
        from apps.evaluations.models import EvaluationTemplate
        from apps.interviews.models import InterviewRound
        from apps.requisitions.models import JobRequisition, JobRole

        c1, _ = Customer.objects.get_or_create(name="Northwind Analytics (Demo)", defaults={
            "industry": "Financial services", "contact_person": "Elena Fischer", "email": "talent@northwind.example",
            "phone": "+91 80 0000 0001", "created_by": hr})
        c2, _ = Customer.objects.get_or_create(name="Contoso Retail Labs (Demo)", defaults={
            "industry": "Retail technology", "contact_person": "Marcus Lee", "email": "hiring@contoso.example",
            "phone": "+91 22 0000 0002", "created_by": hr})
        CustomerContact.objects.get_or_create(customer=c1, email="cto.office@northwind.example",
                                              defaults={"name": "Northwind CTO Office", "designation": "CTO Office"})
        specs = [
            (c1, "Agentic AI Engineer", "Senior Agentic AI Engineer", 4, 8,
             "Google ADK, Vertex AI, Gemini, RAG, Cloud Run, Python"),
            (c2, "AI Architect", "AI Solutions Architect", 8, 15, "GCP, Vertex AI, Solution architecture, Security"),
            (c1, "Agentic AI FDE", "Forward Deployed Engineer – Agentic AI", 3, 7,
             "Google ADK, Customer integration, Python, APIs"),
        ]
        reqs = []
        for customer, role_name, title, lo, hi, skills in specs:
            role = JobRole.objects.get(name=role_name)
            template = EvaluationTemplate.objects.filter(job_role=role).first()
            req, created = JobRequisition.objects.get_or_create(customer=customer, title=title, defaults={
                "job_role": role, "evaluation_template": template, "min_experience_years": lo,
                "max_experience_years": hi, "required_skills": skills, "created_by": hr,
                "description": f"Fictional demo requisition for {title}."})
            if created:
                InterviewRound.objects.create(requisition=req, name="Technical Round 1", sequence=1)
                InterviewRound.objects.create(requisition=req, name="Technical Round 2", sequence=2)
            reqs.append(req)
        return [c1, c2], reqs

    # ------------------------------------------------------------------ candidates & workflow
    def _resume(self, name, skills):
        from apps.core.pdfgen import simple_pdf
        data = simple_pdf([f"{name} – fictional demo resume", "", "Summary: Engineer focused on agentic AI systems.",
                           f"Skills: {skills}", "Experience: Demo Corp (2019–present), Example Labs (2016–2019)",
                           "Education: B.Tech, Example Institute of Technology",
                           "", "This document is generated sample data and describes no real person."],
                          title=f"Resume – {name}")
        return SimpleUploadedFile(f"{name.replace(' ', '_')}_resume.pdf", data, content_type="application/pdf")

    def _candidates(self, users, reqs):
        from apps.candidates.models import CandidateApplication
        from apps.candidates.services import register_candidate
        from apps.candidates.workflow import transition
        from apps.invitations import services as inv
        from apps.invitations.models import CandidateInvitation

        hr = users["hr"]
        created = 0
        skills = "Python, Google ADK, Vertex AI, RAG, GCP"
        for idx, (name, local, state) in enumerate(CANDIDATES):
            email = f"{local}@candidate.example"
            req = reqs[idx % len(reqs)]
            if CandidateApplication.objects.filter(candidate__email=email).exists():
                continue
            created += 1
            if state in ("INVITED", "EXPIRED", "REGISTERED_INVITE"):
                invitation, raw = inv.create_candidate_invitation(requisition=req, email=email, hours=72, user=hr,
                                                                  message="Looking forward to your application.")
                if state == "EXPIRED":
                    CandidateInvitation.objects.filter(pk=invitation.pk).update(expires_at=timezone.now() - timedelta(hours=1))
                    CandidateInvitation.objects.filter(pk=invitation.pk).update(status="EXPIRED")
                    transition(invitation.application, "INVITATION_EXPIRED", hr, "Demo expiry")
                if state == "REGISTERED_INVITE":
                    data = {"email": email, "full_name": name, "phone": f"+91 90000 000{idx:02d}",
                            "total_experience_years": Decimal("6"), "relevant_experience_years": Decimal("3"),
                            "current_company": "Demo Corp", "current_designation": "AI Engineer",
                            "technical_skills": skills}
                    app = register_candidate(data=data, requisition=req, resume_file=self._resume(name, skills),
                                             method="INVITATION", application=invitation.application)
                    CandidateInvitation.objects.filter(pk=invitation.pk).update(status="USED", used_at=timezone.now(),
                                                                               sent_at=timezone.now())
                continue
            data = {"email": email, "full_name": name, "phone": f"+91 90000 000{idx:02d}",
                    "total_experience_years": Decimal(str(4 + idx % 6)), "relevant_experience_years": Decimal(str(2 + idx % 3)),
                    "current_company": ["Demo Corp", "Example Labs", "Sample Systems"][idx % 3],
                    "current_designation": "Senior Software Engineer", "technical_skills": skills,
                    "hr_notes": "Fictional demo candidate."}
            app = register_candidate(data=data, requisition=req, resume_file=self._resume(name, skills), user=hr,
                                     method="MANUAL")
            app.panel_lead = users["lead"]
            app.save(update_fields=["panel_lead"])
            if state == "REGISTERED":
                continue
            if state == "ON_HOLD":
                transition(app, "ON_HOLD", hr, "Candidate requested a later interview date")
                continue
            self._workflow(app, "FINAL_PENDING" if state == "AWAITING" else state, users)
        return created

    def _workflow(self, app, state, users):
        from apps.assessments import services as assess
        from apps.evaluations.services import get_or_create_feedback, save_feedback
        from apps.interviews import services as isvc
        from apps.interviews.models import InterviewSchedule

        hr = users["hr"]
        from apps.interviews.progression import current, decide, R
        rnd = current(app).round
        now = timezone.now()
        interviewers = [users["int1"], users["int2"]] if state != "APPROVED" else [users["int1"], users["int3"]]
        due = now + timedelta(days=3) if state != "OVERDUE" else now + timedelta(minutes=1)
        assignments = isvc.create_assignments(app, round_obj=rnd, interviewers=interviewers, due_at=due, user=hr)
        if state == "ASSIGNED":
            return
        day = (now + timedelta(days=2)).date()
        from datetime import time
        schedule = isvc.schedule_interview(app, round_obj=rnd, user=hr, data={
            "interview_date": day, "start_time": time(10, 0), "end_time": time(11, 0), "time_zone": "Asia/Kolkata",
            "mode": "VIDEO", "meeting_link": "https://meet.example.com/flexc-demo", "location": "",
            "notify_candidate": True, "notify_interviewers": True})
        if state != "SCHEDULED":
            InterviewSchedule.objects.filter(pk=schedule.pk).update(interview_date=(now - timedelta(days=2)).date())
        if state == "OVERDUE":
            from apps.interviews.models import InterviewAssignment
            InterviewAssignment.objects.filter(application=app).update(feedback_due_at=now - timedelta(days=1))
            return
        if state == "SCHEDULED":
            return
        isvc.mark_completed(schedule, hr)
        to_submit = assignments[:1] if state == "IN_PROGRESS" else assignments
        for n, a in enumerate(assignments):
            fb = get_or_create_feedback(a)
            ratings = {}
            for i, tc in enumerate(fb.template_version.competencies.all()):
                value = None if (not tc.is_mandatory and i % 4 == 3) else 3 + ((i + n) % 3)
                if n == 1 and i == 1:
                    value = 2 if tc.is_mandatory else None  # creates a disagreement for the demo
                remark = f"Demonstrated {tc.competency.name.lower()} with a concrete project example during the interview."
                ratings[tc.pk] = (value, value is None, remark)
            cleaned = {
                "overall_technical": 4 - n % 2, "hands_on": 4, "communication": 4, "role_suitability": 4 - n % 2,
                "key_strengths": "Strong hands-on experience building agents with tool calling and retrieval.",
                "technical_gaps": "Limited exposure to large-scale production monitoring of LLM systems.",
                "questions_asked": "Designing a multi-agent workflow; RAG chunking strategy; deployment on Cloud Run.",
                "supporting_evidence": "Walked through a working prototype and explained evaluation metrics used.",
                "decision_reason": "Meets the core technical bar for the role with minor gaps.",
                "customer_recommendation": "Recommended for the role; ramp-up support on production monitoring.",
                "recommendation_justification": "Consistently solid answers backed by practical examples.",
                "practical_observations": "Demonstrated a working retrieval service.",
                "communication_assessment": "Explained the implementation clearly.",
                "recommendation": ("HIRE" if n == 0 else "STRONG_HIRE") if rnd.is_final else ("NEXT" if not n else "HOLD_NEXT"),
                "internal_comments": "Fictional demo feedback – internal only.",
            }
            submit = a in to_submit
            errors = save_feedback(fb, cleaned, ratings, a.interviewer, submit=submit)
            if errors:
                raise CommandError(str(errors))
        if state in ("AWAITING", "IN_PROGRESS"):
            return
        app.refresh_from_db()
        if state == "REJECT":
            decide(current(app), hr, R.REJECTED, "Demo review found insufficient production experience.", confirm=True,
                   customer_summary="More production experience is needed for this position.")
            return
        if state == "HOLD":
            decide(current(app), hr, R.ON_HOLD, "Awaiting confirmation of project scope.")
            return
        decide(current(app), hr, R.APPROVED, "The demonstration met the round criteria.",
               customer_summary="Demonstrated practical design and implementation skills.")
        app.refresh_from_db()
        if state in ("APPROVED", "COMPLETE", "FINAL_PENDING") and current(app):
            return self._workflow(app, state, users)
        if state == "APPROVED":
            assessment = assess.get_current(app)
            approver = users["hr"]
            assess.approve(assessment, approver, {
                "overall_technical": Decimal("4.0"), "hands_on": Decimal("4.0"), "communication": Decimal("4.0"),
                "role_suitability": Decimal("4.0"),
                "profile_summary": f"{app.candidate.full_name} is an engineer with practical agentic AI experience.",
                "approved_strengths": "- Hands-on agent development with tool use\n- Clear explanation of RAG design",
                "approved_improvements": "- Production observability for LLM systems",
                "recommendation": "HIRE", "justification": "Both interviewers recommend hiring; ratings consistently good.",
                "customer_recommendation": "We recommend proceeding with this candidate for the role.",
            })


    def _scenarios(self, users, base):
        from apps.candidates.models import Candidate
        from apps.candidates.services import register_candidate
        from apps.requisitions.models import JobRequisition
        from apps.interviews.models import InterviewRound

        created = 0
        for letter, state in zip("ABCDEF", ("NEXT", "REJECT", "COMPLETE", "AWAITING", "HOLD", "IN_PROGRESS")):
            email = f"progression.{letter.lower()}@candidate.example"
            if Candidate.objects.filter(email=email).exists():
                continue
            count = 4 if letter == "B" else 3
            req, new = JobRequisition.objects.get_or_create(code=f"DEMO-ROUNDS-{count}", defaults={
                "customer": base.customer, "job_role": base.job_role, "evaluation_template": base.evaluation_template,
                "title": f"Interview demonstration · {count} rounds", "created_by": users["hr"]})
            if new:
                names = ["Screening", "Practical assessment", "Technical panel", "Managerial interview"]
                for i, name in enumerate(names[:count], 1):
                    InterviewRound.objects.create(requisition=req, name=name, sequence=i, required_interviewers=2,
                                                   template_version=base.evaluation_template.published_version)
            elif req.title != f"Interview demonstration · {count} rounds":
                continue
            name = f"Demo Candidate {letter}"
            app = register_candidate(data={"full_name": name, "email": email, "technical_skills": "Python, RAG"},
                                     requisition=req, resume_file=self._resume(name, "Python, RAG"), user=users["hr"])
            app.panel_lead = users["lead"]
            app.save(update_fields=["panel_lead"])
            if state == "REJECT":
                self._workflow(app, "NEXT", users)
                app.refresh_from_db()
            self._workflow(app, state, users)
            created += 1
        return created
