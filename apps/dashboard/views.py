"""Role dashboards: HR (06), interviewer (32) and panel lead (38)."""
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import redirect, render
from django.utils import timezone

from apps.accounts.views import role_home_url
from apps.audit.models import AuditLog
from apps.candidates.models import CandidateApplication
from apps.core.permissions import hr_required, interviewer_required, role_required
from apps.interviews.progression import actionable, visible_to_interviewer
from apps.interviews.models import CandidateRound, InterviewAssignment, InterviewSchedule
from apps.invitations.models import CandidateInvitation

S = CandidateApplication.Status
INACTIVE = [S.WITHDRAWN, S.CLOSED, S.INVITATION_EXPIRED, S.INVITATION_REVOKED]


@login_required
def home(request):
    return redirect(role_home_url(request.user))


@hr_required
def hr_dashboard(request):
    from apps.accounts.models import User
    from apps.reports.models import GeneratedReport

    now = timezone.now()
    apps = CandidateApplication.objects.all()
    pending_fb = actionable(InterviewAssignment.objects.filter(is_active=True)).exclude(feedback__status="SUBMITTED")
    stats = {
        "active_candidates": apps.exclude(status__in=INACTIVE).count(),
        "pending_registrations": CandidateInvitation.objects.filter(status__in=["PENDING", "SENT"],
                                                                     expires_at__gt=now).count(),
        "active_interviewers": User.objects.filter(role__in=["INTERVIEWER", "PANEL_LEAD"], is_active=True).count(),
        "scheduled_interviews": InterviewSchedule.objects.filter(status="SCHEDULED", interview_date__gte=now.date()).count(),
        "pending_feedback": pending_fb.count(),
        "overdue_feedback": pending_fb.filter(feedback_due_at__lt=now).count(),
        "completed_assessments": apps.filter(status__in=[S.ASSESSMENT_COMPLETED, S.AWAITING_APPROVAL, S.APPROVED,
                                                         S.REPORT_GENERATED, S.REPORT_DELIVERED]).count(),
        "awaiting_approval": apps.filter(status=S.AWAITING_APPROVAL).count(),
        "reports_ready": GeneratedReport.objects.filter(report_type="CUSTOMER", status="VALID")
        .exclude(deliveries__status="DELIVERED").count(),
    }
    actions = []
    rounds = CandidateRound.objects.filter(application__interview_status="ACTIVE").exclude(application__status="ON_HOLD")
    stats["active_candidates"] = apps.filter(interview_status="ACTIVE").count()
    stats["completed_assessments"] = apps.filter(interview_status="COMPLETED").count()
    stats["rejected"] = apps.filter(interview_status="REJECTED").count()
    stats["ready"] = apps.filter(status=S.APPROVED, interview_status__in=["REJECTED", "COMPLETED"]).count()
    for status, label in [("AWAITING_APPROVAL", "rounds awaiting approval"), ("READY", "next-round assignments"),
                          ("ON_HOLD", "rounds on hold"), ("CLARIFICATION", "clarification requests"),
                          ("REASSESSMENT", "reassessments")]:
        subset = rounds.filter(status=status)
        if status == "READY":
            subset = subset.filter(round__sequence__gt=1)
        count = stats[status] = subset.count()
        if count:
            actions.append(("layers", f"{count} {label}", f"/candidates/?stage={status}", "primary"))
    for outcome in ("REJECTED", "COMPLETED"):
        count = apps.filter(interview_status=outcome, status__in=[S.AWAITING_APPROVAL, S.APPROVED]).count()
        if count:
            actions.append(("file-earmark-pdf", f"{count} {outcome.lower()} candidates awaiting reports",
                            f"/candidates/?outcome={outcome}&needs_report=1", "warning"))
    legacy = apps.filter(interview_status="REVIEW").count()
    if legacy:
        actions.append(("exclamation-triangle", f"{legacy} historical applications need review",
                        "/candidates/?outcome=REVIEW", "warning"))
    if stats["awaiting_approval"]:
        actions.append(("patch-check", f"{stats['awaiting_approval']} assessment(s) awaiting approval",
                        "/candidates/?status=AWAITING_APPROVAL", "warning"))
    if stats["overdue_feedback"]:
        actions.append(("alarm", f"{stats['overdue_feedback']} overdue feedback submission(s)",
                        "/interviews/feedback/?status=OVERDUE", "danger"))
    registered_unassigned = rounds.filter(status="READY", round__sequence=1).count()
    if registered_unassigned:
        actions.append(("person-check", f"{registered_unassigned} registered candidate(s) need interviewers",
                        "/candidates/?stage=FIRST", "primary"))
    approved = stats["ready"]
    if approved:
        actions.append(("file-earmark-pdf", f"{approved} approved assessment(s) ready for report generation",
                        "/reports/", "success"))
    failed = CandidateInvitation.objects.filter(status="DELIVERY_FAILED").count()
    if failed:
        actions.append(("envelope-x", f"{failed} invitation(s) failed to deliver", "/invitations/candidates/?status=DELIVERY_FAILED",
                        "danger"))
    return render(request, "hr/dashboard.html", {
        "stats": stats, "actions": actions,
        "recent": AuditLog.objects.select_related("user").exclude(action__startswith="auth.")[:10],
        "upcoming": InterviewSchedule.objects.filter(status="SCHEDULED", interview_date__gte=now.date())
        .select_related("application__candidate", "round").order_by("interview_date", "start_time")[:8],
        "breadcrumbs": [("Dashboard", None)]})


@interviewer_required
def interviewer_dashboard(request):
    now = timezone.now()
    mine = visible_to_interviewer(InterviewAssignment.objects.filter(interviewer=request.user, is_active=True)).select_related(
        "application__candidate", "application__requisition", "round", "schedule", "feedback")
    pending = actionable(mine).exclude(feedback__status="SUBMITTED")
    stats = {
        "assigned": mine.order_by().values("application").distinct().count(),
        "upcoming": mine.filter(schedule__status="SCHEDULED", schedule__interview_date__gte=now.date()).count(),
        "pending": pending.count(),
        "drafts": pending.filter(feedback__status__in=["DRAFT", "REOPENED"]).count(),
        "completed": mine.filter(feedback__status="SUBMITTED").count(),
        "overdue": pending.filter(feedback_due_at__lt=now).count(),
    }
    return render(request, "interviewer/dashboard.html", {
        "stats": stats, "pending": pending.order_by("feedback_due_at")[:10],
        "upcoming": mine.filter(schedule__status="SCHEDULED", schedule__interview_date__gte=now.date())
        .order_by("schedule__interview_date", "schedule__start_time")[:5],
        "breadcrumbs": [("Dashboard", None)]})


@role_required("PANEL_LEAD", "ADMIN")
def panel_dashboard(request):
    apps = CandidateApplication.objects.filter(panel_lead=request.user).select_related("candidate", "requisition")
    stats = {
        "assigned": apps.count(),
        "completed": apps.filter(status__in=[S.APPROVED, S.REPORT_GENERATED, S.REPORT_DELIVERED]).count(),
        "pending_approval": apps.filter(Q(status=S.AWAITING_APPROVAL) | Q(stages__status="AWAITING_APPROVAL")).distinct().count(),
        "review": apps.filter(Q(status=S.ASSESSMENT_COMPLETED) | Q(status=S.AWAITING_APPROVAL) |
                              Q(status=S.EVALUATION_IN_PROGRESS)).count(),
    }
    mine = InterviewAssignment.objects.filter(interviewer=request.user, is_active=True).exclude(
        feedback__status="SUBMITTED").count()
    return render(request, "panel/dashboard.html", {
        "stats": stats, "applications": apps.order_by("-updated_at"), "my_pending": mine,
        "breadcrumbs": [("Panel lead dashboard", None)]})
