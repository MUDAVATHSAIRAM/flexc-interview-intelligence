"""Interview rounds, interviewer assignments and schedules."""
from datetime import datetime
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.models import AuditedModel, TimeStampedModel


class InterviewRound(TimeStampedModel):
    class Authority(models.TextChoices):
        EITHER = "EITHER", "HR or assigned Panel Lead"
        HR = "HR", "HR"
        PANEL_LEAD = "PANEL_LEAD", "Assigned Panel Lead"

    description = models.TextField(blank=True)
    interview_type = models.CharField(max_length=80, default="Technical")
    template_version = models.ForeignKey("evaluations.EvaluationTemplateVersion", null=True,
                                         on_delete=models.PROTECT, related_name="rounds")
    required_interviewers = models.PositiveIntegerField(default=1)
    approval_role = models.CharField(max_length=12, choices=Authority.choices, default=Authority.EITHER)
    feedback_hours = models.PositiveIntegerField("Feedback deadline (hours after interview)", null=True, blank=True)
    legacy_conflict = models.BooleanField(default=False, editable=False)
    requisition = models.ForeignKey("requisitions.JobRequisition", on_delete=models.CASCADE, related_name="rounds")
    name = models.CharField(max_length=80)
    sequence = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sequence"]
        constraints = [models.UniqueConstraint(fields=["requisition", "name"], name="uniq_round_name"),
                       models.UniqueConstraint(fields=["requisition", "sequence"],
                                               condition=Q(is_active=True, legacy_conflict=False),
                                               name="uniq_live_round_sequence"),
                       models.CheckConstraint(condition=Q(required_interviewers__gte=1), name="positive_panel_size")]

    def __str__(self) -> str:
        return f"Round {self.sequence} · {self.name}"

    @property
    def is_final(self):
        return not self.requisition.rounds.filter(is_active=True, sequence__gt=self.sequence).exists()


class CandidateRound(TimeStampedModel):
    class Status(models.TextChoices):
        LOCKED = "LOCKED", "Locked"
        READY = "READY", "Ready for Assignment"
        ASSIGNED = "ASSIGNED", "Interviewer Assigned"
        SCHEDULED = "SCHEDULED", "Scheduled"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        FEEDBACK_PENDING = "FEEDBACK_PENDING", "Feedback Pending"
        AWAITING_APPROVAL = "AWAITING_APPROVAL", "Awaiting Approval"
        CLARIFICATION = "CLARIFICATION", "Clarification Requested"
        ON_HOLD = "ON_HOLD", "On Hold"
        REASSESSMENT = "REASSESSMENT", "Reassessment Required"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        NOT_CONDUCTED = "NOT_CONDUCTED", "Not Conducted"
        CANCELLED = "CANCELLED", "Cancelled"

    application = models.ForeignKey("candidates.CandidateApplication", on_delete=models.PROTECT,
                                    related_name="stages")
    round = models.ForeignKey(InterviewRound, on_delete=models.PROTECT, related_name="stages")
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.LOCKED, db_index=True)
    opened_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)
    revision = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["round__sequence"]
        constraints = [models.UniqueConstraint(fields=["application", "round"], name="uniq_candidate_round"),
                       models.UniqueConstraint(fields=["application"],
                                               condition=Q(opened_at__isnull=False, finished_at__isnull=True),
                                               name="one_open_round")]

    def __str__(self):
        return f"{self.application} · {self.round}"


class RoundDecision(models.Model):
    stage = models.ForeignKey(CandidateRound, on_delete=models.PROTECT, related_name="decisions")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    previous_status = models.CharField(max_length=24, choices=CandidateRound.Status.choices)
    status = models.CharField(max_length=24, choices=CandidateRound.Status.choices)
    justification = models.TextField()
    customer_summary = models.TextField(blank=True)
    revision = models.PositiveIntegerField()

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["stage", "revision"], name="one_decision_per_revision"),
                       models.UniqueConstraint(fields=["stage"], condition=Q(status__in=["APPROVED", "REJECTED"]),
                                               name="one_terminal_decision")]


class InterviewSchedule(AuditedModel):
    class Mode(models.TextChoices):
        VIDEO = "VIDEO", "Video call"
        PHONE = "PHONE", "Phone"
        IN_PERSON = "IN_PERSON", "In person"

    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Scheduled"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    application = models.ForeignKey("candidates.CandidateApplication", on_delete=models.PROTECT, related_name="schedules")
    round = models.ForeignKey(InterviewRound, on_delete=models.PROTECT, related_name="schedules")
    interview_date = models.DateField(db_index=True)
    start_time = models.TimeField()
    end_time = models.TimeField()
    time_zone = models.CharField(max_length=60, default="Asia/Kolkata")
    mode = models.CharField(max_length=20, choices=Mode.choices, default=Mode.VIDEO)
    meeting_link = models.URLField(blank=True)
    location = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SCHEDULED, db_index=True)
    notify_candidate = models.BooleanField(default=True)
    notify_interviewers = models.BooleanField(default=True)
    reschedule_count = models.PositiveIntegerField(default=0)
    cancel_reason = models.TextField(blank=True)

    class Meta:
        ordering = ["interview_date", "start_time"]

    def __str__(self) -> str:
        return f"{self.application} · {self.round} · {self.interview_date}"

    @property
    def start_at(self):
        return datetime.combine(self.interview_date, self.start_time, tzinfo=ZoneInfo(self.time_zone))

    @property
    def end_at(self):
        return datetime.combine(self.interview_date, self.end_time, tzinfo=ZoneInfo(self.time_zone))

    @property
    def location_label(self) -> str:
        return self.meeting_link or self.location or self.get_mode_display()

    @property
    def has_started(self) -> bool:
        return self.start_at <= timezone.now()

    @property
    def is_past(self) -> bool:
        return self.end_at <= timezone.now()


class InterviewAssignment(AuditedModel):
    application = models.ForeignKey("candidates.CandidateApplication", on_delete=models.PROTECT,
                                    related_name="assignments")
    round = models.ForeignKey(InterviewRound, on_delete=models.PROTECT, related_name="assignments")
    interviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="assignments")
    schedule = models.ForeignKey(InterviewSchedule, null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="assignments")
    competencies = models.ManyToManyField("evaluations.TemplateCompetency", blank=True, related_name="assignments",
                                          help_text="Optional focus competencies for this interviewer.")
    feedback_due_at = models.DateTimeField(db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    reminder_count = models.PositiveIntegerField(default=0)
    deactivated_reason = models.TextField(blank=True)
    reassigned_from = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["feedback_due_at"]
        constraints = [models.UniqueConstraint(fields=["application", "round", "interviewer"],
                                               condition=Q(is_active=True), name="uniq_active_assignment")]

    def __str__(self) -> str:
        return f"{self.interviewer} → {self.application} ({self.round})"

    @property
    def feedback_obj(self):
        try:
            return self.feedback
        except Exception:  # noqa: BLE001 - RelatedObjectDoesNotExist
            return None

    @property
    def feedback_status(self) -> str:
        fb = self.feedback_obj
        if fb is not None and fb.status == "SUBMITTED":
            return "SUBMITTED"
        if fb is not None and fb.status == "REOPENED":
            return "REOPENED"
        if self.feedback_due_at < timezone.now():
            return "OVERDUE"
        if fb is not None:
            return "DRAFT"
        return "PENDING"
