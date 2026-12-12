"""Secure single-use invitations for candidates and interviewers (token hashes only)."""
from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import TimeStampedModel


class InvitationStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    SENT = "SENT", "Sent"
    USED = "USED", "Used"
    EXPIRED = "EXPIRED", "Expired"
    REVOKED = "REVOKED", "Revoked"
    DELIVERY_FAILED = "DELIVERY_FAILED", "Delivery failed"


class BaseInvitation(TimeStampedModel):
    email = models.EmailField(db_index=True)
    token_hash = models.CharField(max_length=64, unique=True)
    status = models.CharField(max_length=20, choices=InvitationStatus.choices, default=InvitationStatus.PENDING,
                              db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    first_opened_at = models.DateTimeField(null=True, blank=True)
    used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    reminder_count = models.PositiveIntegerField(default=0)

    OPEN_STATUSES = (InvitationStatus.PENDING, InvitationStatus.SENT, InvitationStatus.DELIVERY_FAILED)

    class Meta:
        abstract = True
        ordering = ["-created_at"]

    @property
    def is_expired(self) -> bool:
        return self.expires_at <= timezone.now()

    @property
    def is_usable(self) -> bool:
        return self.status in (InvitationStatus.PENDING, InvitationStatus.SENT) and not self.is_expired

    @property
    def effective_status(self) -> str:
        if self.status in self.OPEN_STATUSES and self.is_expired:
            return InvitationStatus.EXPIRED
        return self.status


class CandidateInvitation(BaseInvitation):
    requisition = models.ForeignKey("requisitions.JobRequisition", on_delete=models.PROTECT,
                                    related_name="candidate_invitations")
    application = models.ForeignKey("candidates.CandidateApplication", null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name="invitations")
    message = models.TextField(blank=True)
    replaced_by = models.OneToOneField("self", null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name="replaces")

    class Meta(BaseInvitation.Meta):
        indexes = [models.Index(fields=["email", "status"])]

    def __str__(self) -> str:
        return f"Candidate invitation {self.email} ({self.requisition.code})"


class InterviewerInvitation(BaseInvitation):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="interviewer_invitations")
    replaced_by = models.OneToOneField("self", null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name="replaces")

    def __str__(self) -> str:
        return f"Interviewer invitation {self.email}"
