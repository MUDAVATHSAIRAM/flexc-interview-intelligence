from django.contrib import admin

from .models import CandidateInvitation, InterviewerInvitation


@admin.register(CandidateInvitation)
class CandidateInvitationAdmin(admin.ModelAdmin):
    list_display = ["email", "requisition", "status", "expires_at", "used_at"]
    list_filter = ["status"]
    search_fields = ["email"]
    exclude = ["token_hash"]
    readonly_fields = ["email", "requisition", "application", "status", "expires_at", "sent_at", "used_at",
                       "revoked_at", "invited_by", "replaced_by", "first_opened_at"]


@admin.register(InterviewerInvitation)
class InterviewerInvitationAdmin(admin.ModelAdmin):
    list_display = ["email", "status", "expires_at", "used_at"]
    exclude = ["token_hash"]
    readonly_fields = ["email", "user", "status", "expires_at", "sent_at", "used_at", "revoked_at", "invited_by",
                       "replaced_by", "first_opened_at"]
