"""Configurable, versioned evaluation templates and interviewer feedback."""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from apps.core.models import AuditedModel, TimeStampedModel

DEFAULT_RATING_SCALE = {"1": "Poor", "2": "Basic", "3": "Good", "4": "Very Good", "5": "Excellent"}
RATING_VALIDATORS = [MinValueValidator(1), MaxValueValidator(5)]


class Recommendation(models.TextChoices):
    STRONG_HIRE = "STRONG_HIRE", "Strong Hire"
    HIRE = "HIRE", "Hire"
    HOLD = "HOLD", "Hold"
    REJECT = "REJECT", "Reject"


class ProgressRecommendation(models.TextChoices):
    STRONG_NEXT = "STRONG_NEXT", "Strongly Recommend Next Round"
    NEXT = "NEXT", "Recommend Next Round"
    HOLD_NEXT = "HOLD_NEXT", "Recommend Hold"
    REASSESS = "REASSESS", "Recommend Reassessment"
    NO_NEXT = "NO_NEXT", "Do Not Recommend Next Round"


class EvaluationTemplate(AuditedModel):
    name = models.CharField(max_length=160, unique=True)
    job_role = models.ForeignKey("requisitions.JobRole", on_delete=models.PROTECT, related_name="templates")
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    is_official = models.BooleanField(
        default=False, help_text="Unticked = configurable draft template that still requires FlexC HR approval.")

    class Meta:
        ordering = ["job_role__name", "name"]

    def __str__(self) -> str:
        return self.name

    @property
    def published_version(self):
        return self.versions.filter(status=EvaluationTemplateVersion.Status.PUBLISHED).order_by("-version").first()

    @property
    def draft_version(self):
        return self.versions.filter(status=EvaluationTemplateVersion.Status.DRAFT).order_by("-version").first()

    @property
    def latest_version(self):
        return self.versions.order_by("-version").first()


class EvaluationTemplateVersion(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PUBLISHED = "PUBLISHED", "Published"
        ARCHIVED = "ARCHIVED", "Archived"

    template = models.ForeignKey(EvaluationTemplate, on_delete=models.CASCADE, related_name="versions")
    version = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
    notes = models.TextField(blank=True)
    rating_scale = models.JSONField(default=dict)
    published_at = models.DateTimeField(null=True, blank=True)
    published_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="+")

    class Meta:
        ordering = ["template", "-version"]
        constraints = [models.UniqueConstraint(fields=["template", "version"], name="uniq_template_version")]

    def __str__(self) -> str:
        return f"{self.template.name} v{self.version}"

    def save(self, *args, **kwargs):
        if not self.rating_scale:
            self.rating_scale = dict(DEFAULT_RATING_SCALE)
        super().save(*args, **kwargs)

    @property
    def is_editable(self) -> bool:
        return self.status == self.Status.DRAFT

    @property
    def total_weight(self):
        return sum(tc.weight for tc in self.competencies.all())


class Competency(TimeStampedModel):
    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=80, blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "competencies"

    def __str__(self) -> str:
        return self.name


class TemplateCompetency(TimeStampedModel):
    version = models.ForeignKey(EvaluationTemplateVersion, on_delete=models.CASCADE, related_name="competencies")
    competency = models.ForeignKey(Competency, on_delete=models.PROTECT, related_name="template_links")
    description = models.TextField(blank=True)
    guidance = models.TextField("Evaluation guidance", blank=True)
    weight = models.DecimalField(max_digits=5, decimal_places=2, default=1,
                                 validators=[MinValueValidator(0), MaxValueValidator(100)])
    is_mandatory = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "id"]
        constraints = [models.UniqueConstraint(fields=["version", "competency"], name="uniq_version_competency")]

    def __str__(self) -> str:
        return self.competency.name


class InterviewFeedback(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SUBMITTED = "SUBMITTED", "Submitted"
        REOPENED = "REOPENED", "Reopened for correction"

    assignment = models.OneToOneField("interviews.InterviewAssignment", on_delete=models.PROTECT,
                                      related_name="feedback")
    interviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="feedback")
    template_version = models.ForeignKey(EvaluationTemplateVersion, on_delete=models.PROTECT, related_name="feedback")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
    version = models.PositiveIntegerField(default=1)

    overall_technical = models.PositiveSmallIntegerField("Overall technical rating", null=True, blank=True,
                                                         validators=RATING_VALIDATORS)
    hands_on = models.PositiveSmallIntegerField("Hands-on capability", null=True, blank=True, validators=RATING_VALIDATORS)
    communication = models.PositiveSmallIntegerField(null=True, blank=True, validators=RATING_VALIDATORS)
    role_suitability = models.PositiveSmallIntegerField(null=True, blank=True, validators=RATING_VALIDATORS)

    practical_observations = models.TextField(blank=True)
    communication_assessment = models.TextField(blank=True)
    key_strengths = models.TextField(blank=True)
    technical_gaps = models.TextField(blank=True)
    questions_asked = models.TextField(blank=True)
    supporting_evidence = models.TextField(blank=True)
    decision_reason = models.TextField("Overall assessment", blank=True)
    customer_recommendation = models.TextField(blank=True)
    recommendation_justification = models.TextField(blank=True)
    recommendation = models.CharField(max_length=20, choices=Recommendation.choices + ProgressRecommendation.choices, blank=True)
    internal_comments = models.TextField("Confidential internal comments", blank=True)

    submitted_at = models.DateTimeField(null=True, blank=True)
    reopen_reason = models.TextField(blank=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [models.Index(fields=["interviewer", "status"])]

    def __str__(self) -> str:
        return f"Feedback by {self.interviewer} for {self.assignment.application}"

    @property
    def is_locked(self) -> bool:
        return self.status == self.Status.SUBMITTED

    @property
    def rating_map(self) -> dict:
        return {r.template_competency_id: r for r in self.ratings.all()}

    def snapshot(self) -> dict:
        return {
            "version": self.version,
            "schedule_id": self.assignment.schedule_id,
            "template_version_id": self.template_version_id,
            "status": self.status,
            "submitted_at": self.submitted_at.isoformat() if self.submitted_at else None,
            "overall": {"technical": self.overall_technical, "hands_on": self.hands_on,
                        "communication": self.communication, "role_suitability": self.role_suitability},
            "text": {f: getattr(self, f) for f in TEXT_FIELDS + ["internal_comments"]},
            "recommendation": self.recommendation,
            "ratings": [{"competency": r.template_competency.competency.name, "rating": r.rating, "remarks": r.remarks}
                        for r in self.ratings.select_related("template_competency__competency")],
        }


TEXT_FIELDS = ["practical_observations", "communication_assessment", "key_strengths", "technical_gaps", "questions_asked", "supporting_evidence", "decision_reason",
               "customer_recommendation", "recommendation_justification"]


class CompetencyRating(TimeStampedModel):
    feedback = models.ForeignKey(InterviewFeedback, on_delete=models.CASCADE, related_name="ratings")
    template_competency = models.ForeignKey(TemplateCompetency, on_delete=models.PROTECT, related_name="ratings")
    rating = models.PositiveSmallIntegerField(null=True, blank=True, validators=RATING_VALIDATORS,
                                              help_text="Empty = N/A (not assessed). N/A is never treated as zero.")
    remarks = models.TextField("Evidence / remarks", blank=True)

    class Meta:
        ordering = ["template_competency__display_order"]
        constraints = [models.UniqueConstraint(fields=["feedback", "template_competency"], name="uniq_feedback_competency")]

    def __str__(self) -> str:
        return f"{self.template_competency}: {self.rating or 'N/A'}"


class FeedbackRevision(models.Model):
    feedback = models.ForeignKey(InterviewFeedback, on_delete=models.CASCADE, related_name="revisions")
    version = models.PositiveIntegerField()
    snapshot = models.JSONField()
    reason = models.TextField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["feedback", "version"], name="uniq_feedback_revision")]
