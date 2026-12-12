from django.urls import path

from . import views

app_name = "invitations"
urlpatterns = [
    path("candidates/", views.candidate_invitation_list, name="candidate_list"),
    path("candidates/new/", views.invite_candidate, name="invite_candidate"),
    path("candidates/<int:pk>/resend/", views.resend_candidate_invitation, name="candidate_resend"),
    path("candidates/<int:pk>/revoke/", views.revoke_candidate_invitation, name="candidate_revoke"),
    path("interviewers/new/", views.invite_interviewer, name="invite_interviewer"),
    path("interviewers/<int:user_pk>/resend/", views.resend_interviewer_invitation, name="interviewer_resend"),
    # Public candidate portal (no account required)
    path("register/success/", views.candidate_register_success, name="register_success"),
    path("register/<str:token>/", views.candidate_register, name="register"),
]
