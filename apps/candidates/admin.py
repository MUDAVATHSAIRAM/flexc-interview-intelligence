from django.contrib import admin
from apps.core.admin import WorkflowAdmin

from .models import Candidate, CandidateApplication, CandidateResume


class ApplicationInline(admin.TabularInline):
    can_delete = False
    model = CandidateApplication
    extra = 0
    fields = ["requisition", "status", "registration_method"]
    readonly_fields = fields


@admin.register(Candidate)
class CandidateAdmin(WorkflowAdmin):
    list_display = ["reference", "full_name", "email", "phone"]
    search_fields = ["full_name", "email", "reference"]
    inlines = [ApplicationInline]


@admin.register(CandidateApplication)
class CandidateApplicationAdmin(WorkflowAdmin):
    list_display = ["reference", "candidate", "requisition", "status", "registration_method", "updated_at"]
    list_filter = ["status", "registration_method"]
    search_fields = ["reference", "candidate__full_name", "candidate__email"]


@admin.register(CandidateResume)
class CandidateResumeAdmin(WorkflowAdmin):
    list_display = ["application", "original_filename", "size_bytes", "is_current", "created_at"]
