from django.urls import path

from . import views

app_name = "requisitions"
urlpatterns = [
    path("", views.requisition_list, name="list"),
    path("new/", views.requisition_form, name="create"),
    path("<int:pk>/", views.requisition_detail, name="detail"),
    path("<int:pk>/edit/", views.requisition_form, name="edit"),
]
