from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import EmployeeProfile, InterviewerExpertise, User


class ProfileInline(admin.StackedInline):
    model = EmployeeProfile
    can_delete = False


class ExpertiseInline(admin.TabularInline):
    model = InterviewerExpertise
    extra = 0


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ["email"]
    list_display = ["email", "first_name", "last_name", "role", "is_active", "last_activity"]
    list_filter = ["role", "is_active", "is_staff"]
    search_fields = ["email", "first_name", "last_name"]
    inlines = [ProfileInline, ExpertiseInline]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal", {"fields": ("first_name", "last_name")}),
        ("Role & permissions", {"fields": ("role", "can_approve_assessments", "can_manage_templates",
                                           "can_authorize_delivery", "is_active", "is_staff", "is_superuser",
                                           "groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "date_joined", "last_activity")}),
    )
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "role", "password1", "password2")}),)
