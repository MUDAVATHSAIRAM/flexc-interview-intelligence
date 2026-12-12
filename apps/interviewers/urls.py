from django.urls import path

from . import views

app_name = "interviewers"
urlpatterns = [
    path("", views.interviewer_list, name="list"),
    path("<int:pk>/", views.interviewer_detail, name="detail"),
    path("<int:pk>/edit/", views.interviewer_edit, name="edit"),
    path("<int:pk>/toggle/", views.interviewer_toggle, name="toggle"),
]
