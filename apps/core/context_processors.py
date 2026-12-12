from django.conf import settings


def app_context(request):
    ctx = {"APP_NAME": "FlexC Interview Intelligence", "APP_SUBTITLE": "Interview Evaluation & Candidate Assessment System"}
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        from apps.notifications.models import Notification
        from apps.core import permissions as p

        ctx["unread_notifications"] = Notification.objects.filter(recipient=user, is_read=False).count()
        ctx["recent_notifications"] = Notification.objects.filter(recipient=user).order_by("-created_at")[:5]
        ctx["is_hr"] = p.has_role(user, *p.HR_ROLES)
        ctx["is_admin"] = p.has_role(user, p.ADMIN)
        ctx["is_panel_lead"] = p.has_role(user, p.PANEL_LEAD)
        ctx["is_interviewer"] = user.role == p.INTERVIEWER
        ctx["user_can_approve"] = p.can_approve(user)
        ctx["user_can_manage_templates"] = p.can_manage_templates(user)
    ctx["DEBUG"] = settings.DEBUG
    return ctx
