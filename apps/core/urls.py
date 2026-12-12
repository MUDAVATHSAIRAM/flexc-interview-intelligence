from django.urls import path

from . import views

app_name = "core"
urlpatterns = [
    path("", views.system_admin, name="system"),
    path("users/new/", views.user_form, name="user_create"),
    path("users/<int:pk>/", views.user_form, name="user_edit"),
    path("users/<int:pk>/password-link/", views.send_password_setup, name="user_password_link"),
    path("session-expired/", views.session_expired, name="session_expired"),
]
