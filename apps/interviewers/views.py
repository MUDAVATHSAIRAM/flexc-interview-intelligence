"""Interviewer management (10), profile & workload (12), edit, activate/deactivate."""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.models import User, get_or_create_profile
from apps.accounts.services import expertise_text, update_profile
from apps.audit.services import log_action
from apps.core.permissions import hr_required
from apps.core.utils import apply_sort, paginate, querystring_without_page, search_filter
from apps.interviews.services import workload_queryset

from .forms import InterviewerEditForm


@hr_required
def interviewer_list(request):
    qs = workload_queryset().select_related("profile").prefetch_related("expertise", "interviewer_invitations")
    q = request.GET.get("q", "").strip()
    qs = search_filter(qs, q, ["email", "first_name", "last_name", "profile__designation", "expertise__skill"]).distinct()
    status = request.GET.get("status")
    if status == "active":
        qs = qs.filter(is_active=True)
    elif status == "inactive":
        qs = qs.filter(is_active=False).exclude(password__startswith="!")
    elif status == "invited":
        qs = qs.filter(is_active=False, password__startswith="!")
    if request.GET.get("role"):
        qs = qs.filter(role=request.GET["role"])
    qs = apply_sort(qs, request.GET.get("sort"), {"name": "first_name", "email": "email", "workload": "active_count",
                                                   "activity": "last_activity"}, "first_name")
    return render(request, "hr/interviewer_list.html", {
        "page": paginate(request, qs), "q": q, "status": status, "qs": querystring_without_page(request),
        "breadcrumbs": [("Interviewers", None)]})


def _interviewer(pk):
    return get_object_or_404(User.objects.filter(role__in=["INTERVIEWER", "PANEL_LEAD"]), pk=pk)


@hr_required
def interviewer_detail(request, pk):
    user = _interviewer(pk)
    profile = get_or_create_profile(user)
    assignments = user.assignments.select_related("application__candidate", "application__requisition", "round",
                                                  "schedule", "feedback").order_by("-created_at")
    active = [a for a in assignments if a.is_active and a.feedback_status != "SUBMITTED"]
    completed = [a for a in assignments if a.feedback_status == "SUBMITTED"]
    pending = [a for a in active if a.feedback_status in ("PENDING", "DRAFT", "OVERDUE", "REOPENED")]
    from apps.audit.models import AuditLog
    activity = AuditLog.objects.filter(user=user)[:30]
    invitation = user.interviewer_invitations.order_by("-created_at").first()
    return render(request, "hr/interviewer_detail.html", {
        "interviewer": user, "profile": profile, "active": active, "completed": completed, "pending": pending,
        "history": assignments, "activity": activity, "invitation": invitation, "now": timezone.now(),
        "awaiting_activation": not user.has_usable_password(),
        "breadcrumbs": [("Interviewers", "interviewers:list"), (str(user), None)]})


@hr_required
def interviewer_edit(request, pk):
    user = _interviewer(pk)
    profile = get_or_create_profile(user)
    form = InterviewerEditForm(request.POST or None, initial={
        "first_name": user.first_name, "last_name": user.last_name, "role": user.role, "designation": profile.designation,
        "phone": profile.phone, "expertise": expertise_text(user), "max_weekly_interviews": profile.max_weekly_interviews,
        "can_approve_assessments": user.can_approve_assessments})
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        update_profile(user, first_name=d["first_name"], last_name=d["last_name"], designation=d["designation"],
                       phone=d["phone"], expertise=d["expertise"])
        user.role = d["role"]
        user.can_approve_assessments = d["can_approve_assessments"] and d["role"] == "PANEL_LEAD"
        user.save(update_fields=["role", "can_approve_assessments"])
        if d.get("max_weekly_interviews") is not None:
            profile.refresh_from_db()
            profile.max_weekly_interviews = d["max_weekly_interviews"]
            profile.save(update_fields=["max_weekly_interviews", "updated_at"])
        log_action(request.user, "interviewer.updated", obj=user)
        messages.success(request, "Interviewer profile updated.")
        return redirect("interviewers:detail", pk=pk)
    return render(request, "hr/interviewer_edit.html", {
        "form": form, "interviewer": user,
        "breadcrumbs": [("Interviewers", "interviewers:list"), (str(user), ("interviewers:detail", user.pk)), ("Edit", None)]})


@hr_required
@require_POST
def interviewer_toggle(request, pk):
    """Activate/deactivate. Never deletes – historical assessments are preserved."""
    user = _interviewer(pk)
    if not user.has_usable_password():
        messages.error(request, "This interviewer has not activated the account yet. Resend the invitation instead.")
        return redirect("interviewers:detail", pk=pk)
    user.is_active = not user.is_active
    user.save(update_fields=["is_active"])
    log_action(request.user, "interviewer.activated" if user.is_active else "interviewer.deactivated", obj=user)
    if not user.is_active:
        pending = user.assignments.filter(is_active=True).exclude(feedback__status="SUBMITTED").count()
        msg = "Interviewer deactivated. Access is disabled; history is preserved."
        if pending:
            msg += f" {pending} pending assignment(s) should be reassigned from Feedback tracking."
        messages.warning(request, msg)
    else:
        messages.success(request, "Interviewer activated.")
    return redirect("interviewers:detail", pk=pk)
