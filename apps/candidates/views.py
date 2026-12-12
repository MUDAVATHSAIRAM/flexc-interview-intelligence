"""Candidate management (13), add (14), manual registration (16), profile (18)."""
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.audit.models import AuditLog
from apps.audit.services import log_action
from apps.core.files import private_file_response
from apps.core.permissions import can_view_application, hr_required, require, role_required
from apps.core.utils import apply_sort, csv_response, paginate, querystring_without_page, search_filter
from apps.interviews.models import InterviewAssignment
from apps.requisitions.models import JobRequisition

from . import workflow
from .forms import HRNotesForm, ManualRegistrationForm, PanelLeadForm, ResumeUploadForm, StatusForm
from .models import CandidateApplication
from .services import attach_resume, find_possible_duplicates, register_candidate


def _filtered(request):
    qs = CandidateApplication.objects.select_related("candidate", "requisition", "requisition__customer").prefetch_related(
        Prefetch("assignments", queryset=InterviewAssignment.objects.filter(is_active=True).select_related("interviewer")))
    q = request.GET.get("q", "").strip()
    qs = search_filter(qs, q, ["candidate__full_name", "candidate__email", "candidate__reference", "reference",
                               "requisition__code", "requisition__title", "candidate__technical_skills"])
    for param, field in [("status", "status"), ("requisition", "requisition_id"), ("method", "registration_method")]:
        if request.GET.get(param):
            qs = qs.filter(**{field: request.GET[param]})
    if request.GET.get("outcome"):
        qs = qs.filter(interview_status=request.GET["outcome"])
    if request.GET.get("needs_report"):
        qs = qs.filter(status__in=["APPROVED", "AWAITING_APPROVAL"])
    stage = request.GET.get("stage")
    if stage:
        condition = {"stages__status": stage}
        if stage == "FIRST":
            condition = {"stages__status": "READY", "stages__round__sequence": 1}
        elif stage == "READY":
            condition["stages__round__sequence__gt"] = 1
        qs = qs.filter(interview_status="ACTIVE", **condition).exclude(status="ON_HOLD").distinct()
    qs = apply_sort(qs, request.GET.get("sort"), {
        "name": "candidate__full_name", "ref": "candidate__reference", "req": "requisition__code",
        "exp": "candidate__total_experience_years", "status": "status", "updated": "updated_at"}, "-updated_at")
    return qs, q


@hr_required
def candidate_list(request):
    qs, q = _filtered(request)
    return render(request, "hr/candidate_list.html", {
        "page": paginate(request, qs), "q": q, "qs": querystring_without_page(request),
        "outcomes": CandidateApplication.Process.choices, "statuses": CandidateApplication.Status.choices, "methods": CandidateApplication.Method.choices,
        "requisitions": JobRequisition.objects.all(), "breadcrumbs": [("Candidates", None)]})


@role_required("ADMIN", "HR")
def candidate_export(request):
    if not (request.user.role == "ADMIN" or request.user.is_superuser or request.user.can_approve_assessments):
        # Export is limited to administrators and HR users with approval authority.
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    qs, _ = _filtered(request)
    log_action(request.user, "candidate.exported", detail={"count": qs.count()})
    rows = ([a.candidate.reference, a.reference, a.candidate.full_name, a.candidate.email, a.requisition.code,
             a.requisition.title, a.candidate.total_experience_years, a.get_registration_method_display(),
             a.get_status_display(), ", ".join(str(x.interviewer) for x in a.assignments.all()),
             a.updated_at.strftime("%Y-%m-%d %H:%M")] for a in qs)
    return csv_response("candidates.csv", ["Candidate ID", "Application", "Name", "Email", "Requisition", "Job title",
                                           "Experience", "Registration", "Status", "Interviewers", "Last updated"], rows)


@hr_required
def add_candidate(request):
    return render(request, "hr/add_candidate.html", {
        "breadcrumbs": [("Candidates", "candidates:list"), ("Add candidate", None)]})


@hr_required
def manual_registration(request):
    initial = {}
    if request.GET.get("requisition"):
        initial["requisition"] = request.GET["requisition"]
    form = ManualRegistrationForm(request.POST or None, request.FILES or None, initial=initial)
    duplicates = []
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        duplicates = list(find_possible_duplicates(d["email"], d["phone"], d["full_name"]))
        exact = [c for c in duplicates if c.email == d["email"].lower()]
        if duplicates and not d.get("confirm_duplicate"):
            messages.warning(request, "Possible duplicate candidates found. Review them and tick the confirmation "
                                      "to continue (an existing email reuses that candidate record).")
        else:
            try:
                app = register_candidate(data=d, requisition=d["requisition"], resume_file=d["resume"],
                                         user=request.user, method="MANUAL")
            except (ValueError, ValidationError) as exc:
                form.add_error(None, str(exc) if isinstance(exc, ValueError) else exc.messages[0])
            else:
                messages.success(request, f"Candidate {app.candidate.full_name} registered ({app.reference})."
                                 + (" Existing candidate record reused." if exact else ""))
                return redirect("candidates:detail", pk=app.pk)
    return render(request, "hr/manual_registration.html", {
        "form": form, "duplicates": duplicates,
        "breadcrumbs": [("Candidates", "candidates:list"), ("Add candidate", "candidates:add"), ("Manual registration", None)]})


@role_required("ADMIN", "HR", "PANEL_LEAD")
def candidate_detail(request, pk):
    app = get_object_or_404(CandidateApplication.objects.select_related(
        "candidate", "requisition__customer", "requisition__job_role", "panel_lead"), pk=pk)
    require(can_view_application(request.user, app) and request.user.role != "INTERVIEWER")
    if request.user.role == "PANEL_LEAD" and app.panel_lead_id != request.user.pk:
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    assignments = app.assignments.select_related("interviewer", "round", "schedule", "feedback").order_by(
        "round__sequence", "id")
    activity = AuditLog.objects.filter(Q(related_application_id=app.pk)).select_related("user")[:100]
    other_apps = app.candidate.applications.exclude(pk=app.pk).select_related("requisition")
    if not request.user.is_hr:
        other_apps = other_apps.none()
    assessment = app.assessments.filter(is_current=True).first()
    from apps.interviews.progression import timeline
    return render(request, "hr/candidate_profile.html", {
        **timeline(app, request.user),
        "application": app, "candidate": app.candidate, "assignments": assignments, "activity": activity,
        "resumes": app.resumes.all(), "schedules": app.schedules.select_related("round"),
        "reports": app.reports.all(), "assessment": assessment, "other_apps": other_apps,
        "invitations": app.invitations.all(), "status_form": StatusForm(application=app),
        "panel_form": PanelLeadForm(initial={"panel_lead": app.panel_lead_id}),
        "resume_form": ResumeUploadForm(), "notes_form": HRNotesForm(initial={"hr_notes": app.hr_notes}),
        "tab": request.GET.get("tab", "overview"),
        "breadcrumbs": [("Candidates", "candidates:list"), (app.candidate.display_name, None)]})


@role_required("ADMIN", "HR", "PANEL_LEAD")
def resume_download(request, pk, resume_pk):
    app = get_object_or_404(CandidateApplication, pk=pk)
    require(can_view_application(request.user, app))
    resume = get_object_or_404(app.resumes, pk=resume_pk)
    log_action(request.user, "candidate.resume_viewed", obj=app)
    return private_file_response(resume.file, resume.original_filename, inline=request.GET.get("download") != "1")


@hr_required
@require_POST
def resume_upload(request, pk):
    app = get_object_or_404(CandidateApplication, pk=pk)
    form = ResumeUploadForm(request.POST, request.FILES)
    if form.is_valid():
        attach_resume(app, form.cleaned_data["resume"], user=request.user, source="HR")
        messages.success(request, "Resume uploaded. Previous versions are kept.")
    else:
        messages.error(request, "; ".join(e for errs in form.errors.values() for e in errs))
    return redirect(f"/candidates/{pk}/?tab=resume")


@hr_required
@require_POST
@transaction.atomic
def change_status(request, pk):
    app = get_object_or_404(CandidateApplication.objects.select_for_update(), pk=pk)
    form = StatusForm(request.POST, application=app)
    if form.is_valid():
        try:
            workflow.transition(app, form.cleaned_data["status"], request.user, form.cleaned_data["note"])
            messages.success(request, f"Status changed to {app.get_status_display()}.")
        except workflow.InvalidTransition as exc:
            messages.error(request, str(exc))
    else:
        messages.error(request, "That status change is not allowed.")
    return redirect("candidates:detail", pk=pk)


@hr_required
@require_POST
@transaction.atomic
def set_panel_lead(request, pk):
    app = get_object_or_404(CandidateApplication.objects.select_for_update(), pk=pk)
    form = PanelLeadForm(request.POST)
    if form.is_valid():
        lead = form.cleaned_data["panel_lead"]
        if lead == app.panel_lead:
            return redirect("candidates:detail", pk=pk)
        if lead and app.stages.filter(round__approval_role="PANEL_LEAD", finished_at__isnull=True).exists():
            if not lead.can_approve_assessments or app.assignments.filter(
                    interviewer=lead, round__approval_role="PANEL_LEAD", round__stages__application=app,
                    round__stages__finished_at__isnull=True).exists():
                messages.error(request, "Choose an independent Panel Lead with approval permission.")
                return redirect("candidates:detail", pk=pk)
        app.panel_lead = lead
        app.updated_by = request.user
        app.save(update_fields=["panel_lead", "updated_by", "updated_at"])
        log_action(request.user, "candidate.panel_lead_set", obj=app, detail={"panel_lead": str(app.panel_lead or "-")})
        if app.panel_lead:
            from apps.notifications.services import notify
            notify(app.panel_lead, "ASSIGNMENT", f"Panel lead: {app.candidate.display_name}",
                   "You were assigned as panel lead.", f"/candidates/{app.pk}/")
        messages.success(request, "Panel lead updated.")
    return redirect("candidates:detail", pk=pk)


@hr_required
@require_POST
def save_notes(request, pk):
    app = get_object_or_404(CandidateApplication, pk=pk)
    form = HRNotesForm(request.POST)
    if form.is_valid():
        app.hr_notes = form.cleaned_data["hr_notes"]
        app.updated_by = request.user
        app.save(update_fields=["hr_notes", "updated_by", "updated_at"])
        log_action(request.user, "candidate.notes_updated", obj=app)
        messages.success(request, "Internal notes saved.")
    return redirect("candidates:detail", pk=pk)
