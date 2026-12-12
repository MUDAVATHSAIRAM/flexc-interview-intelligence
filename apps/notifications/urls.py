from django.urls import path

from . import views

app_name = "notifications"
urlpatterns = [
    path("", views.notification_center, name="center"),
    path("<int:pk>/read/", views.mark_read, name="mark_read"),
    path("read-all/", views.mark_all_read, name="mark_all_read"),
    path("automation/", views.automation_settings, name="automation"),
    path("email/", views.email_settings, name="email"),
    path("email/logs/", views.email_logs, name="email_logs"),
    path("email/logs/<int:pk>/", views.email_detail, name="email_detail"),
    path("email/logs/<int:pk>/retry/", views.email_retry, name="email_retry"),
    path("email/process/", views.process_now, name="process_now"),
]
