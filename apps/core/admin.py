from django.contrib import admin

from .models import ApplicationSettings


@admin.register(ApplicationSettings)
class ApplicationSettingsAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not ApplicationSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


class WorkflowAdmin(admin.ModelAdmin):
    """Workflow records are changed exclusively through the audited portal."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
