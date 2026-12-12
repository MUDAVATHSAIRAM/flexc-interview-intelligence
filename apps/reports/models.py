"""Generated PDF reports, delivery history and secure download tokens."""
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import TimeStampedModel
from apps.core.storage import private_storage


def report_upload_to(instance, filename):
    return f"reports/{timezone.now():%Y/%m}/{uuid.uuid4().hex}.pdf"


class GeneratedReport(TimeStampedModel):
    class Type(models.TextChoices):
        INTERNAL = "INTERNAL", "Internal assessment report"
        CUSTOMER = "CUSTOMER", "Customer assessment report"

    class Status(models.TextChoices):
        VALID = "VALID", "Valid"
        INVALIDATED = "INVALIDATED", "Invalidated"

    application = models.ForeignKey("candidates.CandidateApplication", on_delete=models.PROTECT, related_name="reports")
    assessment = models.ForeignKey("assessments.ConsolidatedAssessment", on_delete=models.PROTECT,
                                   related_name="reports")
    report_type = models.CharField(max_length=20, choices=Type.choices, db_index=True)
    version = models.PositiveIntegerField(default=1)
    file = models.FileField(storage=private_storage, upload_to=report_upload_to, max_length=255)
    file_size = models.PositiveIntegerField(default=0)
    sha256 = models.CharField(max_length=64, blank=True)
    includes_resume = models.BooleanField(default=False)
    resume_note = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.VALID, db_index=True)
    generated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["application", "report_type", "version"],
                                               name="uniq_report_version")]

    def __str__(self) -> str:
        return f"{self.get_report_type_display()} v{self.version} – {self.application}"

    @property
    def download_name(self) -> str:
        cand = self.application.candidate.display_name.replace(" ", "_")
        kind = "Internal" if self.report_type == self.Type.INTERNAL else "Customer"
        return f"FlexC_{kind}_Assessment_{cand}_v{self.version}.pdf"

    @property
    def delivery_status(self) -> str:
        if self.report_type != self.Type.CUSTOMER:
            return "—"
        last = self.deliveries.order_by("-created_at").first()
        return last.status if last else "NOT_DELIVERED"


class ReportAccessToken(TimeStampedModel):
    report = models.ForeignKey(GeneratedReport, on_delete=models.CASCADE, related_name="access_tokens")
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    max_downloads = models.PositiveIntegerField(default=5)
    download_count = models.PositiveIntegerField(default=0)
    revoked = models.BooleanField(default=False)
    last_accessed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    @property
    def is_usable(self) -> bool:
        return (not self.revoked and self.expires_at > timezone.now() and self.download_count < self.max_downloads
                and self.report.status == GeneratedReport.Status.VALID)


class ReportDelivery(TimeStampedModel):
    class Method(models.TextChoices):
        ATTACHMENT = "ATTACHMENT", "Email attachment"
        LINK = "LINK", "Secure download link"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        DELIVERED = "DELIVERED", "Delivered"
        FAILED = "FAILED", "Failed"

    report = models.ForeignKey(GeneratedReport, on_delete=models.PROTECT, related_name="deliveries")
    contact = models.ForeignKey("customers.CustomerContact", null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="deliveries")
    recipient_email = models.EmailField()
    subject = models.CharField(max_length=255)
    body = models.TextField()
    method = models.CharField(max_length=20, choices=Method.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    access_token = models.ForeignKey(ReportAccessToken, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="deliveries")
    authorized_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    delivered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "report deliveries"

    def __str__(self) -> str:
        return f"{self.report} → {self.recipient_email}"
