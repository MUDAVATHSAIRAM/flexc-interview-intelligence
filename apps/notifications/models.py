"""In-app notifications, the database-backed email queue and reminder rules."""
from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import TimeStampedModel


class Notification(TimeStampedModel):
    class Category(models.TextChoices):
        REGISTRATION = "REGISTRATION", "Candidate registration"
        INVITATION = "INVITATION", "Interviewer invitation"
        ASSIGNMENT = "ASSIGNMENT", "Assignment"
        FEEDBACK = "FEEDBACK", "Feedback submission"
        APPROVAL = "APPROVAL", "Pending approval"
        EMAIL_FAILURE = "EMAIL_FAILURE", "Email delivery failure"
        REMINDER = "REMINDER", "Reminder"
        REPORT = "REPORT", "Report"
        SYSTEM = "SYSTEM", "System"

    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.SYSTEM, db_index=True)
    title = models.CharField(max_length=200)
    message = models.TextField(blank=True)
    link_url = models.CharField(max_length=300, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["recipient", "is_read"])]

    def __str__(self) -> str:
        return self.title

    @property
    def icon(self) -> str:
        return {"REGISTRATION": "person-plus", "INVITATION": "envelope-paper", "ASSIGNMENT": "calendar-check",
                "FEEDBACK": "clipboard-check", "APPROVAL": "patch-check", "EMAIL_FAILURE": "exclamation-octagon",
                "REMINDER": "alarm", "REPORT": "file-earmark-pdf"}.get(self.category, "bell")


class EmailQueue(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PROCESSING = "PROCESSING", "Processing"
        SENT = "SENT", "Sent"
        FAILED = "FAILED", "Failed"
        CANCELLED = "CANCELLED", "Cancelled"

    template_key = models.CharField(max_length=60, db_index=True)
    to_email = models.EmailField(db_index=True)
    subject = models.CharField(max_length=255)
    body_text = models.TextField()
    body_html = models.TextField(blank=True)
    attachments = models.JSONField(default=list, blank=True,
                                   help_text="List of {path, filename} in private storage.")
    dedupe_key = models.CharField(max_length=200, unique=True, null=True, blank=True)
    contains_secret = models.BooleanField(default=False, help_text="Body holds a one-time link; redacted after sending.")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    retry_count = models.PositiveIntegerField(default=0)
    max_retries = models.PositiveIntegerField(default=3)
    scheduled_at = models.DateTimeField(default=timezone.now, db_index=True)
    locked_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)
    related_type = models.CharField(max_length=60, blank=True)
    related_id = models.CharField(max_length=40, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "scheduled_at"])]

    def __str__(self) -> str:
        return f"{self.template_key} → {self.to_email} ({self.status})"


class EmailDeliveryLog(models.Model):
    job = models.ForeignKey(EmailQueue, on_delete=models.CASCADE, related_name="logs")
    attempt = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=20)
    message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class ReminderRule(TimeStampedModel):
    class Code(models.TextChoices):
        REGISTRATION_PENDING = "REGISTRATION_PENDING", "Candidate registration reminder"
        INVITATION_EXPIRY = "INVITATION_EXPIRY", "Invitation expiration notification"
        INTERVIEW_UPCOMING = "INTERVIEW_UPCOMING", "Upcoming interview reminder"
        FEEDBACK_OVERDUE = "FEEDBACK_OVERDUE", "Pending feedback reminder"

    code = models.CharField(max_length=40, choices=Code.choices, unique=True)
    is_active = models.BooleanField(default=True)
    offset_hours = models.PositiveIntegerField(
        default=24, help_text="Registration: hours before expiry. Interview: hours before start. Feedback: hours after due date.")
    repeat_every_hours = models.PositiveIntegerField(default=24, help_text="Repeat interval (feedback reminders).")
    max_occurrences = models.PositiveIntegerField(default=3)

    class Meta:
        ordering = ["code"]

    def __str__(self) -> str:
        return self.get_code_display()

    @classmethod
    def get(cls, code: str) -> "ReminderRule":
        defaults = {
            "REGISTRATION_PENDING": dict(offset_hours=24, repeat_every_hours=24, max_occurrences=1),
            "INVITATION_EXPIRY": dict(offset_hours=0, repeat_every_hours=0, max_occurrences=1),
            "INTERVIEW_UPCOMING": dict(offset_hours=24, repeat_every_hours=0, max_occurrences=1),
            "FEEDBACK_OVERDUE": dict(offset_hours=0, repeat_every_hours=24, max_occurrences=3),
        }
        obj, _ = cls.objects.get_or_create(code=code, defaults=defaults.get(code, {}))
        return obj

    @classmethod
    def ensure_defaults(cls) -> None:
        for code in cls.Code.values:
            cls.get(code)
