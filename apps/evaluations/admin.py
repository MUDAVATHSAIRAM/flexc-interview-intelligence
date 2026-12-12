from django.contrib import admin
from apps.core.admin import WorkflowAdmin

from .models import (Competency, CompetencyRating, EvaluationTemplate, EvaluationTemplateVersion, FeedbackRevision,
                     InterviewFeedback, TemplateCompetency)


class TemplateCompetencyInline(admin.TabularInline):
    model = TemplateCompetency
    extra = 0


@admin.register(EvaluationTemplateVersion)
class VersionAdmin(WorkflowAdmin):
    list_display = ["template", "version", "status", "published_at"]
    inlines = [TemplateCompetencyInline]


class RatingInline(admin.TabularInline):
    model = CompetencyRating
    extra = 0


@admin.register(InterviewFeedback)
class FeedbackAdmin(WorkflowAdmin):
    list_display = ["assignment", "interviewer", "status", "recommendation", "submitted_at"]
    list_filter = ["status", "recommendation"]
    inlines = [RatingInline]


admin.site.register(EvaluationTemplate, WorkflowAdmin)
admin.site.register(Competency, WorkflowAdmin)
admin.site.register(FeedbackRevision, WorkflowAdmin)
