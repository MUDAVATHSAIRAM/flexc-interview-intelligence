from django.db import models
from django.utils import timezone

from apps.core.models import AuditedModel, TimeStampedModel


class JobRole(TimeStampedModel):
    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class JobRequisition(AuditedModel):
    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        ON_HOLD = "ON_HOLD", "On hold"
        CLOSED = "CLOSED", "Closed"

    code = models.CharField("Requisition ID", max_length=30, unique=True, blank=True)
    customer = models.ForeignKey("customers.Customer", on_delete=models.PROTECT, related_name="requisitions")
    job_role = models.ForeignKey(JobRole, on_delete=models.PROTECT, related_name="requisitions")
    title = models.CharField("Job title", max_length=160)
    description = models.TextField("Job description", blank=True)
    min_experience_years = models.DecimalField(max_digits=4, decimal_places=1, default=0)
    max_experience_years = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    required_skills = models.TextField(blank=True, help_text="Comma separated")
    evaluation_template = models.ForeignKey("evaluations.EvaluationTemplate", on_delete=models.PROTECT,
                                            related_name="requisitions")
    positions = models.PositiveIntegerField("Number of positions", default=1)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "customer"])]

    def __str__(self) -> str:
        return f"{self.code} · {self.title}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.code:
            self.code = f"REQ-{timezone.now():%Y}-{self.pk:04d}"
            JobRequisition.objects.filter(pk=self.pk).update(code=self.code)

    @property
    def experience_label(self) -> str:
        lo = f"{self.min_experience_years:g}"
        if self.max_experience_years:
            return f"{lo}–{self.max_experience_years:g} yrs"
        return f"{lo}+ yrs"

    @property
    def skills_list(self) -> list[str]:
        return [s.strip() for s in self.required_skills.split(",") if s.strip()]

    @property
    def is_open(self) -> bool:
        return self.status == self.Status.OPEN
