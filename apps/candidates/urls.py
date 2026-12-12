from django.urls import path

from . import views

app_name = "candidates"
urlpatterns = [
    path("", views.candidate_list, name="list"),
    path("export/", views.candidate_export, name="export"),
    path("add/", views.add_candidate, name="add"),
    path("add/manual/", views.manual_registration, name="manual"),
    path("<int:pk>/", views.candidate_detail, name="detail"),
    path("<int:pk>/resume/<int:resume_pk>/", views.resume_download, name="resume"),
    path("<int:pk>/resume/upload/", views.resume_upload, name="resume_upload"),
    path("<int:pk>/status/", views.change_status, name="status"),
    path("<int:pk>/panel-lead/", views.set_panel_lead, name="panel_lead"),
    path("<int:pk>/notes/", views.save_notes, name="notes"),
]
