from django.contrib import admin
from apps.core.admin import WorkflowAdmin

from .models import GeneratedReport, ReportAccessToken, ReportDelivery


@admin.register(GeneratedReport)
class GeneratedReportAdmin(WorkflowAdmin):
    list_display = ["application", "report_type", "version", "status", "created_at"]
    list_filter = ["report_type", "status"]


@admin.register(ReportDelivery)
class ReportDeliveryAdmin(WorkflowAdmin):
    list_display = ["report", "recipient_email", "method", "status", "created_at"]


@admin.register(ReportAccessToken)
class ReportAccessTokenAdmin(WorkflowAdmin):
    list_display = ["report", "expires_at", "download_count", "max_downloads", "revoked"]
    exclude = ["token_hash"]
