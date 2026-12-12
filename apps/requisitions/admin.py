from django.contrib import admin
from apps.core.admin import WorkflowAdmin

from .models import JobRequisition, JobRole

admin.site.register(JobRole, WorkflowAdmin)


@admin.register(JobRequisition)
class JobRequisitionAdmin(WorkflowAdmin):
    list_display = ["code", "title", "customer", "job_role", "status", "created_at"]
    list_filter = ["status", "job_role"]
    search_fields = ["code", "title", "customer__name"]
