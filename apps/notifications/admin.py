from django.contrib import admin

from .models import EmailDeliveryLog, EmailQueue, Notification, ReminderRule


@admin.register(EmailQueue)
class EmailQueueAdmin(admin.ModelAdmin):
    list_display = ["created_at", "template_key", "to_email", "status", "retry_count", "sent_at"]
    list_filter = ["status", "template_key"]
    search_fields = ["to_email", "subject"]


admin.site.register(Notification)
admin.site.register(EmailDeliveryLog)
admin.site.register(ReminderRule)
