"""Candidate registration services used by both manual and invitation flows."""
from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.audit.services import log_action
from apps.core.validators import validate_pdf_upload

from .models import Candidate, CandidateApplication, CandidateResume

CANDIDATE_FIELDS = ["full_name", "phone", "total_experience_years", "current_company", "current_designation",
                    "technical_skills"]


def find_possible_duplicates(email: str, phone: str = "", full_name: str = "", exclude_pk=None):
    """Rule-based duplicate detection on email, phone and name."""
    cond = Q(email__iexact=email or "-")
    if phone:
        digits = "".join(ch for ch in phone if ch.isdigit())
        if len(digits) >= 7:
            cond |= Q(phone__endswith=digits[-10:])
    if full_name and len(full_name) > 3:
        cond |= Q(full_name__iexact=full_name.strip())
    qs = Candidate.objects.filter(cond)
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    return qs


def attach_resume(application: CandidateApplication, uploaded_file, user=None, source="HR") -> CandidateResume:
    from pypdf import PdfReader

    digest = validate_pdf_upload(uploaded_file)
    uploaded_file.seek(0)
    pages = len(PdfReader(uploaded_file).pages)
    uploaded_file.seek(0)
    application.resumes.filter(is_current=True).update(is_current=False)
    resume = CandidateResume(application=application, original_filename=uploaded_file.name[:255],
                             size_bytes=uploaded_file.size, sha256=digest, page_count=pages, source=source,
                             uploaded_by=user if user is not None and getattr(user, "is_authenticated", False) else None)
    resume.file.save(uploaded_file.name, uploaded_file, save=False)
    resume.save()
    log_action(user, "candidate.resume_uploaded", obj=application, detail={"file": resume.original_filename})
    return resume


@transaction.atomic
def register_candidate(*, data: dict, requisition, resume_file, user=None, method="MANUAL",
                       application: CandidateApplication | None = None) -> CandidateApplication:
    """Create or update Candidate + CandidateApplication. Shared by manual and invitation flows."""
    from apps.interviews.progression import initialize
    from apps.requisitions.models import JobRequisition
    requisition = JobRequisition.objects.select_for_update().get(pk=requisition.pk)
    if application:
        application = CandidateApplication.objects.select_for_update().get(pk=application.pk)
        if (application.requisition_id != requisition.pk or application.is_registered
                or application.candidate.email != data["email"].strip().lower()):
            raise ValidationError("This application cannot be registered again.")
    email = data["email"].strip().lower()
    candidate, created = Candidate.objects.select_for_update().get_or_create(email=email)
    for field in CANDIDATE_FIELDS:
        if field in data and data[field] not in (None, ""):
            setattr(candidate, field, data[field])
    if created and user is not None and getattr(user, "is_authenticated", False):
        candidate.created_by = user
    candidate.save()

    if application is None:
        application, app_created = CandidateApplication.objects.select_for_update().get_or_create(
            candidate=candidate, requisition=requisition,
            defaults={"registration_method": method, "status": CandidateApplication.Status.REGISTERED,
                      "created_by": user if user is not None and getattr(user, "is_authenticated", False) else None})
        if not app_created and application.is_registered:
            raise ValueError("This candidate is already registered for the selected requisition.")
    application.registration_method = method
    application.relevant_experience_years = data.get("relevant_experience_years")
    if data.get("hr_notes"):
        application.hr_notes = data["hr_notes"]
    application.registered_at = timezone.now()
    application.save()
    if application.status != CandidateApplication.Status.REGISTERED:
        from .workflow import transition
        transition(application, CandidateApplication.Status.REGISTERED, user, f"Registered via {method.lower()}")
    initialize(application, user)
    if method == "MANUAL":
        from apps.notifications.services import hr_users, notify
        from django.urls import reverse
        notify(hr_users(), "REGISTRATION", f"Registration completed · {candidate.display_name}",
               str(requisition), reverse("candidates:detail", args=[application.pk]))
    if resume_file:
        attach_resume(application, resume_file, user=user, source="CANDIDATE" if method == "INVITATION" else "HR")
    log_action(user, "candidate.registered", obj=application, detail={"method": method})
    return application
