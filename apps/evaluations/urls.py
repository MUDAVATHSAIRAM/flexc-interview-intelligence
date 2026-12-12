from django.urls import path

from . import views

app_name = "evaluations"
urlpatterns = [
    path("templates/", views.template_list, name="template_list"),
    path("templates/new/", views.template_form, name="template_create"),
    path("templates/<int:pk>/edit/", views.template_form, name="template_edit"),
    path("templates/<int:pk>/builder/", views.template_builder, name="builder"),
    path("templates/<int:pk>/new-version/", views.template_new_version, name="new_version"),
    path("templates/<int:pk>/versions/<int:version_pk>/publish/", views.template_publish, name="publish"),
    path("templates/<int:pk>/duplicate/", views.template_duplicate, name="duplicate"),
    path("templates/<int:pk>/toggle/", views.template_toggle, name="template_toggle"),
    path("assignment/<int:assignment_pk>/evaluate/", views.evaluate, name="evaluate"),
    path("feedback/<int:pk>/", views.feedback_detail, name="feedback_detail"),
    path("feedback/<int:pk>/submitted/", views.submitted, name="submitted"),
    path("feedback/<int:pk>/reopen/", views.reopen, name="reopen"),
    path("history/", views.history, name="history"),
]
