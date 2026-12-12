"""Consolidated assessments, human final recommendations and approval history."""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel
from apps.evaluations.models import Recommendation

SCORE_VALIDATORS = [MinValueValidator(1), MaxValueValidator(5)]


class ConsolidatedAssessment(TimeStampedModel):
    class Status(models.TextChoices):
        PRELIMINARY = "PRELIMINARY", "Preliminary"
        AWAITING_APPROVAL = "AWAITING_APPROVAL", "Awaiting approval"
        APPROVED = "APPROVED", "Approved"
        INVALIDATED = "INVALIDATED", "Invalidated"

    application = models.ForeignKey("candidates.CandidateApplication", on_delete=models.PROTECT,
                                    related_name="assessments")
    version = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PRELIMINARY, db_index=True)
    is_current = models.BooleanField(default=True)
    data = models.JSONField(default=dict, blank=True, help_text="Latest computed consolidation.")
    approved_snapshot = models.JSONField(default=dict, blank=True,
                                         help_text="Frozen snapshot used for customer reports.")
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")

    class Meta:
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(fields=["application", "version"], name="uniq_assessment_version"),
            models.UniqueConstraint(fields=["application"], condition=Q(is_current=True),
                                    name="uniq_current_assessment"),
        ]

    def __str__(self) -> str:
        return f"Assessment v{self.version} – {self.application}"

    @property
    def is_approved(self) -> bool:
        return self.status == self.Status.APPROVED


class FinalRecommendation(TimeStampedModel):
    assessment = models.OneToOneField(ConsolidatedAssessment, on_delete=models.CASCADE, related_name="final")
    overall_technical = models.DecimalField(max_digits=3, decimal_places=1, validators=SCORE_VALIDATORS)
    hands_on = models.DecimalField("Hands-on capability", max_digits=3, decimal_places=1, validators=SCORE_VALIDATORS)
    communication = models.DecimalField(max_digits=3, decimal_places=1, validators=SCORE_VALIDATORS)
    role_suitability = models.DecimalField(max_digits=3, decimal_places=1, validators=SCORE_VALIDATORS)
    profile_summary = models.TextField("Approved candidate profile summary", blank=True)
    approved_strengths = models.TextField()
    approved_improvements = models.TextField("Approved areas of improvement")
    recommendation = models.CharField(max_length=20, choices=Recommendation.choices)
    justification = models.TextField("Mandatory justification")
    customer_recommendation = models.TextField("Customer-facing recommendation")
    prepared_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    def __str__(self) -> str:
        return f"{self.get_recommendation_display()} – {self.assessment.application}"


class AssessmentApproval(models.Model):
    class Action(models.TextChoices):
        APPROVED = "APPROVED", "Approved"
        REOPENED = "REOPENED", "Reopened"
        CORRECTION_REQUESTED = "CORRECTION_REQUESTED", "Correction requested"
        INVALIDATED = "INVALIDATED", "Invalidated"

    assessment = models.ForeignKey(ConsolidatedAssessment, on_delete=models.CASCADE, related_name="approvals")
    action = models.CharField(max_length=30, choices=Action.choices)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    comment = models.TextField(blank=True)
    snapshot = models.JSONField(default=dict, blank=True)
    is_valid = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.get_action_display()} – {self.assessment}"
