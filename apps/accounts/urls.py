from django.urls import path

from apps.invitations import views as invitation_views

from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("forgot-password/", views.PasswordResetView.as_view(), name="password_reset"),
    path("forgot-password/sent/", views.PasswordResetDoneView.as_view(), name="password_reset_done"),
    path("reset/<uidb64>/<token>/", views.PasswordResetConfirmView.as_view(), name="password_reset_confirm"),
    path("reset/complete/", views.PasswordResetCompleteView.as_view(), name="password_reset_complete"),
    path("activate/<str:token>/", invitation_views.interviewer_activation, name="activate"),
    path("profile/", views.profile_view, name="profile"),
]
