from django.urls import path

from . import views

app_name = "dashboard"
urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/hr/", views.hr_dashboard, name="hr"),
    path("dashboard/interviewer/", views.interviewer_dashboard, name="interviewer"),
    path("dashboard/panel/", views.panel_dashboard, name="panel"),
]
