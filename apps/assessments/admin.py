from django.contrib import admin
from apps.core.admin import WorkflowAdmin

from .models import AssessmentApproval, ConsolidatedAssessment, FinalRecommendation


@admin.register(ConsolidatedAssessment)
class ConsolidatedAssessmentAdmin(WorkflowAdmin):
    list_display = ["application", "version", "status", "is_current", "approved_at"]
    list_filter = ["status", "is_current"]


admin.site.register(FinalRecommendation, WorkflowAdmin)
admin.site.register(AssessmentApproval, WorkflowAdmin)
