"""Shared base models and the singleton ApplicationSettings."""
from __future__ import annotations

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class AuditedModel(TimeStampedModel):
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        abstract = True


DEFAULT_PRIVACY_NOTICE = (
    "PLACEHOLDER – requires FlexC approval. The information you submit (contact details, "
    "experience and resume) will be used by FlexC solely to evaluate your candidature for the "
    "position shown above and may be shared with the hiring customer in an assessment report. "
    "Your data is stored on FlexC-controlled servers and retained according to FlexC's data "
    "retention policy. Contact the FlexC HR team to request access to or deletion of your data."
)


class ApplicationSettings(TimeStampedModel):
    """Singleton row holding run-time configurable automation and workflow rules."""

    REPORT_DELIVERY_CHOICES = [("ATTACHMENT", "Email attachment"), ("LINK", "Secure download link")]

    candidate_invitation_hours = models.PositiveIntegerField(default=48)
    interviewer_invitation_hours = models.PositiveIntegerField(default=48)
    max_email_retries = models.PositiveIntegerField(default=3, validators=[MaxValueValidator(10)])
    report_delivery_method = models.CharField(max_length=20, choices=REPORT_DELIVERY_CHOICES, default="ATTACHMENT")
    report_link_expiry_hours = models.PositiveIntegerField(default=72)
    report_link_max_downloads = models.PositiveIntegerField(default=5)
    append_resume_to_customer_report = models.BooleanField(default=True)
    combined_customer_pdf = models.BooleanField(
        default=True, help_text="Combine assessment and resume in one PDF (otherwise resume is a separate file)."
    )
    disagreement_threshold = models.DecimalField(
        max_digits=3, decimal_places=1, default=2,
        validators=[MinValueValidator(1), MaxValueValidator(4)],
        help_text="Flag a competency when interviewer ratings differ by at least this many points.",
    )
    min_weight_coverage = models.DecimalField(
        max_digits=4, decimal_places=2, default=0.60,
        validators=[MinValueValidator(0), MaxValueValidator(1)],
        help_text="Minimum share of total competency weight that must be assessed for a weighted rating.",
    )
    allowed_email_domains = models.CharField(
        max_length=500, blank=True, help_text="Comma separated employee email domains (blank = any)."
    )
    data_retention_days = models.PositiveIntegerField(
        default=730, help_text="Proposed retention period for closed candidate records (requires FlexC approval)."
    )
    privacy_notice = models.TextField(default=DEFAULT_PRIVACY_NOTICE)

    class Meta:
        verbose_name = "application settings"
        verbose_name_plural = "application settings"

    def __str__(self) -> str:
        return "Application settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls) -> "ApplicationSettings":
        obj, created = cls.objects.get_or_create(
            pk=1,
            defaults={
                "candidate_invitation_hours": settings.CANDIDATE_INVITATION_EXPIRY_HOURS,
                "interviewer_invitation_hours": settings.INTERVIEWER_INVITATION_EXPIRY_HOURS,
                "allowed_email_domains": ",".join(settings.ALLOWED_EMPLOYEE_EMAIL_DOMAINS),
            },
        )
        return obj

    @property
    def domain_list(self) -> list[str]:
        return [d.strip().lower().lstrip("@") for d in self.allowed_email_domains.split(",") if d.strip()]
