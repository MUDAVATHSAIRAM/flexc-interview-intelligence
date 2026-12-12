"""Candidate, application (candidate × requisition) and resume models."""
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import AuditedModel, TimeStampedModel
from apps.core.storage import private_storage


class Candidate(AuditedModel):
    reference = models.CharField(max_length=20, unique=True, blank=True)
    full_name = models.CharField(max_length=160, blank=True)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=30, blank=True, db_index=True)
    total_experience_years = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    current_company = models.CharField(max_length=160, blank=True)
    current_designation = models.CharField(max_length=160, blank=True)
    technical_skills = models.TextField(blank=True)

    class Meta:
        ordering = ["full_name", "email"]
        indexes = [models.Index(fields=["full_name"])]

    def __str__(self) -> str:
        return self.full_name or self.email

    def save(self, *args, **kwargs):
        self.email = (self.email or "").strip().lower()
        super().save(*args, **kwargs)
        if not self.reference:
            self.reference = f"CAND-{self.pk:06d}"
            Candidate.objects.filter(pk=self.pk).update(reference=self.reference)

    @property
    def display_name(self) -> str:
        return self.full_name or self.email

    @property
    def skills_list(self) -> list[str]:
        return [s.strip() for s in self.technical_skills.split(",") if s.strip()]


class CandidateApplication(AuditedModel):
    class Status(models.TextChoices):
        INVITED = "INVITED", "Invited"
        REGISTRATION_PENDING = "REGISTRATION_PENDING", "Registration pending"
        REGISTERED = "REGISTERED", "Registered"
        INTERVIEW_ASSIGNED = "INTERVIEW_ASSIGNED", "Interview assigned"
        INTERVIEW_SCHEDULED = "INTERVIEW_SCHEDULED", "Interview scheduled"
        EVALUATION_IN_PROGRESS = "EVALUATION_IN_PROGRESS", "Evaluation in progress"
        ASSESSMENT_COMPLETED = "ASSESSMENT_COMPLETED", "Assessment completed"
        AWAITING_APPROVAL = "AWAITING_APPROVAL", "Awaiting approval"
        APPROVED = "APPROVED", "Approved"
        REPORT_GENERATED = "REPORT_GENERATED", "Report generated"
        REPORT_DELIVERED = "REPORT_DELIVERED", "Report delivered"
        INVITATION_EXPIRED = "INVITATION_EXPIRED", "Invitation expired"
        INVITATION_REVOKED = "INVITATION_REVOKED", "Invitation revoked"
        INTERVIEW_CANCELLED = "INTERVIEW_CANCELLED", "Interview cancelled"
        ON_HOLD = "ON_HOLD", "On hold"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"
        CLOSED = "CLOSED", "Closed"

    class Process(models.TextChoices):
        PENDING = "PENDING", "Pending registration"
        ACTIVE = "ACTIVE", "In progression"
        COMPLETED = "COMPLETED", "Completed"
        REJECTED = "REJECTED", "Rejected"
        REVIEW = "REVIEW", "Legacy · manual review required"
        STOPPED = "STOPPED", "Closed or withdrawn"

    interview_status = models.CharField(max_length=16, choices=Process.choices, default=Process.PENDING, db_index=True)

    @property
    def report_eligible(self):
        return self.interview_status in (self.Process.COMPLETED, self.Process.REJECTED)

    class Method(models.TextChoices):
        INVITATION = "INVITATION", "Email invitation"
        MANUAL = "MANUAL", "Manual registration"

    reference = models.CharField(max_length=24, unique=True, blank=True)
    candidate = models.ForeignKey(Candidate, on_delete=models.PROTECT, related_name="applications")
    requisition = models.ForeignKey("requisitions.JobRequisition", on_delete=models.PROTECT, related_name="applications")
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.REGISTERED, db_index=True)
    status_before_hold = models.CharField(max_length=30, blank=True)
    registration_method = models.CharField(max_length=20, choices=Method.choices, default=Method.MANUAL)
    relevant_experience_years = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    hr_notes = models.TextField("Internal HR notes", blank=True)
    panel_lead = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                   related_name="led_applications", limit_choices_to={"role": "PANEL_LEAD"})
    registered_at = models.DateTimeField(null=True, blank=True)
    status_changed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [models.UniqueConstraint(fields=["candidate", "requisition"], name="uniq_candidate_requisition")]
        indexes = [models.Index(fields=["status", "requisition"])]

    def __str__(self) -> str:
        return f"{self.candidate.display_name} – {self.requisition.title}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.reference:
            self.reference = f"FLX-{timezone.now():%y}-{self.pk:05d}"
            CandidateApplication.objects.filter(pk=self.pk).update(reference=self.reference)

    @property
    def current_resume(self):
        return self.resumes.filter(is_current=True).order_by("-created_at").first()

    @property
    def is_registered(self) -> bool:
        return self.status not in {self.Status.INVITED, self.Status.REGISTRATION_PENDING,
                                   self.Status.INVITATION_EXPIRED, self.Status.INVITATION_REVOKED}

    @property
    def progress_percent(self) -> int:
        order = [self.Status.INVITED, self.Status.REGISTRATION_PENDING, self.Status.REGISTERED,
                 self.Status.INTERVIEW_ASSIGNED, self.Status.INTERVIEW_SCHEDULED, self.Status.EVALUATION_IN_PROGRESS,
                 self.Status.ASSESSMENT_COMPLETED, self.Status.AWAITING_APPROVAL, self.Status.APPROVED,
                 self.Status.REPORT_GENERATED, self.Status.REPORT_DELIVERED]
        try:
            return int(100 * (order.index(self.status) + 1) / len(order))
        except ValueError:
            return 0


def resume_upload_to(instance, filename):
    return f"resumes/{timezone.now():%Y/%m}/{uuid.uuid4().hex}.pdf"


class CandidateResume(TimeStampedModel):
    class Source(models.TextChoices):
        CANDIDATE = "CANDIDATE", "Candidate portal"
        HR = "HR", "HR upload"
        SEED = "SEED", "Demo data"

    application = models.ForeignKey(CandidateApplication, on_delete=models.CASCADE, related_name="resumes")
    file = models.FileField(storage=private_storage, upload_to=resume_upload_to, max_length=255)
    original_filename = models.CharField(max_length=255)
    size_bytes = models.PositiveIntegerField(default=0)
    sha256 = models.CharField(max_length=64, db_index=True)
    page_count = models.PositiveIntegerField(default=0)
    is_current = models.BooleanField(default=True)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.HR)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.original_filename
