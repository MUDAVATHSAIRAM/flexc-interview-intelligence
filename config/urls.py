"""Root URL configuration."""
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("", include("apps.dashboard.urls")),
    path("accounts/", include("apps.accounts.urls")),
    path("customers/", include("apps.customers.urls")),
    path("requisitions/", include("apps.requisitions.urls")),
    path("candidates/", include("apps.candidates.urls")),
    path("invitations/", include("apps.invitations.urls")),
    path("interviewers/", include("apps.interviewers.urls")),
    path("interviews/", include("apps.interviews.urls")),
    path("evaluations/", include("apps.evaluations.urls")),
    path("assessments/", include("apps.assessments.urls")),
    path("reports/", include("apps.reports.urls")),
    path("notifications/", include("apps.notifications.urls")),
    path("analytics/", include("apps.analytics.urls")),
    path("audit/", include("apps.audit.urls")),
    path("system/", include("apps.core.urls")),
]

handler403 = "apps.core.views.error_403"
handler404 = "apps.core.views.error_404"
handler500 = "apps.core.views.error_500"

admin.site.site_header = "FlexC Interview Intelligence – Administration"
admin.site.site_title = "FlexC Admin"
