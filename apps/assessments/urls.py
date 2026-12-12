from django.urls import path

from . import views

app_name = "assessments"
urlpatterns = [
    path("<int:pk>/", views.consolidated, name="consolidated"),
    path("<int:pk>/approve/", views.approve, name="approve"),
    path("<int:pk>/reopen/", views.reopen, name="reopen"),
]
