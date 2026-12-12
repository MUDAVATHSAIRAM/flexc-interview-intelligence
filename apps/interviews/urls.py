from django.urls import path

from . import views

app_name = "interviews"
urlpatterns = [
    path("approvals/", views.approvals, name="approvals"),
    path("approvals/<int:pk>/", views.review, name="review"),
    path("application/<int:pk>/assign/", views.assign, name="assign"),
    path("application/<int:pk>/schedule/", views.schedule, name="schedule"),
    path("schedule/<int:schedule_pk>/edit/", views.edit_schedule, name="edit_schedule"),
    path("schedule/<int:schedule_pk>/cancel/", views.cancel_schedule, name="cancel_schedule"),
    path("schedule/<int:schedule_pk>/complete/", views.complete_schedule, name="complete_schedule"),
    path("calendar/", views.calendar_view, name="calendar"),
    path("feedback/", views.feedback_tracking, name="feedback_tracking"),
    path("assignment/<int:assignment_pk>/remind/", views.send_reminder, name="remind"),
    path("assignment/<int:assignment_pk>/reassign/", views.reassign, name="reassign"),
    path("mine/", views.my_assignments, name="my_assignments"),
    path("mine/<int:pk>/", views.assigned_detail, name="assigned_detail"),
    path("mine/<int:pk>/resume/", views.assigned_resume, name="assigned_resume"),
]
