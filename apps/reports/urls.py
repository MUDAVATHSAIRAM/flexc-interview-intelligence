from django.urls import path

from . import views

app_name = "reports"
urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("deliveries/", views.delivery_history, name="delivery_history"),
    path("application/<int:pk>/", views.application_reports, name="application"),
    path("application/<int:pk>/preview/<str:report_type>/", views.preview, name="preview"),
    path("application/<int:pk>/generate/", views.generate, name="generate"),
    path("application/<int:pk>/deliver/", views.deliver, name="deliver"),
    path("file/<int:report_pk>/", views.download, name="download"),
    path("links/<int:token_pk>/revoke/", views.revoke_link, name="revoke_link"),
    path("download/<str:token>/", views.secure_download, name="secure_download"),
]
