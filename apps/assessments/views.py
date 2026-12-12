"""Consolidated assessment (23), final approval (24) and panel lead review (38–39)."""
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.candidates.models import CandidateApplication
from apps.core.permissions import can_approve, can_review_application, require, review_required
from apps.evaluations.forms import ReopenForm

from . import services
from .consolidation import consolidate, suggested_final_values
from .models import ConsolidatedAssessment
from apps.interviews.progression import eligible
from .forms import FinalRecommendationForm, ReasonForm


def _get_app(request, pk):
    app = get_object_or_404(CandidateApplication.objects.select_related("candidate", "requisition__customer",
                                                                        "requisition__job_role", "panel_lead"), pk=pk)
    require(can_review_application(request.user, app))
    return app


@review_required
def consolidated(request, pk):
    app = _get_app(request, pk)
    assessment = app.assessments.filter(is_current=True).first() or ConsolidatedAssessment(application=app)
    data = assessment.data if assessment.is_approved or app.interview_status == "REVIEW" else consolidate(app)
    from .models import AssessmentApproval
    history = AssessmentApproval.objects.filter(assessment__application=app).select_related("assessment", "user")
    return render(request, "hr/consolidated_assessment.html", {
        "application": app, "assessment": assessment, "data": data, "history": history,
        "can_approve": can_approve(request.user) and app.report_eligible and not app.assignments.filter(
            interviewer=request.user, feedback__status="SUBMITTED").exists(), "reopen_form": ReopenForm(), "reason_form": ReasonForm(),
        "panel_mode": request.user.role == "PANEL_LEAD",
        "breadcrumbs": [("Candidates", "candidates:list"), (app.candidate.display_name, ("candidates:detail", app.pk)),
                        ("Consolidated assessment", None)]})


@review_required
def approve(request, pk):
    app = _get_app(request, pk)
    if not can_approve(request.user):
        raise PermissionDenied
    require(not app.assignments.filter(interviewer=request.user, feedback__status="SUBMITTED").exists())
    if not eligible(app):
        messages.error(request, "Complete round review before final approval.")
        return redirect("candidates:detail", pk=pk)
    assessment = get_object_or_404(app.assessments, is_current=True)
    if assessment.status == "APPROVED":
        messages.info(request, "This assessment is already approved.")
        return redirect("assessments:consolidated", pk=pk)
    data = assessment.data
    existing = getattr(assessment, "final", None) if hasattr(assessment, "final") else None
    initial = suggested_final_values(data) if existing is None else {}
    form = FinalRecommendationForm(request.POST or None, instance=existing, initial=initial)
    if app.interview_status == "REJECTED":
        form.fields["recommendation"].choices = [("REJECT", "Reject")]
        form.fields["customer_recommendation"].label = "Approved customer-facing rejection explanation"
    if request.method == "POST" and form.is_valid():
        final_data = {k: v for k, v in form.cleaned_data.items() if k != "confirm"}
        try:
            services.approve(assessment, request.user, final_data)
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
        else:
            messages.success(request, "Final assessment approved. You can now generate reports.")
            return redirect("reports:application", pk=app.pk)
    return render(request, "hr/final_approval.html", {
        "application": app, "assessment": assessment, "data": data, "form": form,
        "breadcrumbs": [("Candidates", "candidates:list"), (app.candidate.display_name, ("candidates:detail", app.pk)),
                        ("Consolidated assessment", ("assessments:consolidated", app.pk)), ("Final approval", None)]})


@review_required
@require_POST
def reopen(request, pk):
    app = _get_app(request, pk)
    assessment = get_object_or_404(app.assessments, is_current=True)
    form = ReasonForm(request.POST)
    if not form.is_valid():
        messages.error(request, "A reason of at least 10 characters is required.")
        return redirect("assessments:consolidated", pk=pk)
    try:
        services.reopen_assessment(assessment, request.user, form.cleaned_data["reason"])
        messages.success(request, "Approval reopened. Previous approval and reports are invalidated for delivery.")
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    return redirect("assessments:consolidated", pk=pk)
