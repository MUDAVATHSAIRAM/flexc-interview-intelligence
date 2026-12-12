"""Role and object-level permission helpers."""
from __future__ import annotations

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied

ADMIN = "ADMIN"
HR = "HR"
PANEL_LEAD = "PANEL_LEAD"
INTERVIEWER = "INTERVIEWER"

HR_ROLES = (ADMIN, HR)
REVIEW_ROLES = (ADMIN, HR, PANEL_LEAD)


def has_role(user, *roles) -> bool:
    return bool(user and user.is_authenticated and user.is_active and (user.role in roles or user.is_superuser))


def role_required(*roles):
    """View decorator: login + one of roles (superusers always pass)."""

    def decorator(view):
        @login_required
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not has_role(request.user, *roles):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


hr_required = role_required(*HR_ROLES)
admin_required = role_required(ADMIN)
review_required = role_required(*REVIEW_ROLES)
interviewer_required = role_required(INTERVIEWER, PANEL_LEAD, HR, ADMIN)


class RoleRequiredMixin(LoginRequiredMixin):
    allowed_roles: tuple = ()

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not has_role(request.user, *self.allowed_roles):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)


def can_approve(user) -> bool:
    return has_role(user, ADMIN) or (has_role(user, HR, PANEL_LEAD) and user.can_approve_assessments)


def can_manage_templates(user) -> bool:
    return has_role(user, ADMIN) or (has_role(user, HR) and user.can_manage_templates)


def can_view_application(user, application) -> bool:
    """Object-level check for a CandidateApplication."""
    if has_role(user, *HR_ROLES):
        return True
    if has_role(user, PANEL_LEAD) and application.panel_lead_id == user.id:
        return True
    return application.assignments.filter(interviewer=user, is_active=True).exists()


def can_review_application(user, application) -> bool:
    if has_role(user, *HR_ROLES):
        return True
    return has_role(user, PANEL_LEAD) and application.panel_lead_id == user.id


def require(condition: bool) -> None:
    if not condition:
        raise PermissionDenied
