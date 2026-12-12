from django.contrib import admin
from apps.core.admin import WorkflowAdmin

from .models import InterviewAssignment, InterviewRound, InterviewSchedule


@admin.register(InterviewAssignment)
class InterviewAssignmentAdmin(WorkflowAdmin):
    list_display = ["application", "round", "interviewer", "feedback_due_at", "is_active"]
    list_filter = ["is_active"]


admin.site.register(InterviewRound, WorkflowAdmin)
admin.site.register(InterviewSchedule, WorkflowAdmin)
