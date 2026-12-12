"""Evaluation template management (screens 40–41) and the interviewer evaluation form (35–37)."""
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.audit.services import log_action
from apps.core.permissions import (can_manage_templates, can_review_application, has_role, interviewer_required,
                                   require, role_required)
from apps.core.utils import paginate

from . import template_services as ts
from .forms import (CompetencyFormSet, DuplicateForm, FeedbackForm, RatingScaleForm, ReopenForm, TemplateForm)
from .models import EvaluationTemplate, EvaluationTemplateVersion, InterviewFeedback
from .services import FeedbackLocked, feedback_for_form, get_or_create_feedback, parse_ratings, reopen_feedback, save_feedback


def _require_template_admin(user):
    if not can_manage_templates(user):
        raise PermissionDenied


# ------------------------------------------------------------------ templates
@role_required("ADMIN", "HR")
def template_list(request):
    qs = EvaluationTemplate.objects.select_related("job_role").annotate(
        version_count=Count("versions", distinct=True), req_count=Count("requisitions", distinct=True))
    if request.GET.get("role"):
        qs = qs.filter(job_role_id=request.GET["role"])
    if request.GET.get("status") == "active":
        qs = qs.filter(is_active=True)
    elif request.GET.get("status") == "inactive":
        qs = qs.filter(is_active=False)
    from apps.requisitions.models import JobRole
    return render(request, "hr/template_list.html", {
        "templates": qs, "roles": JobRole.objects.all(), "can_manage": can_manage_templates(request.user),
        "breadcrumbs": [("Evaluation templates", None)]})


@role_required("ADMIN", "HR")
def template_form(request, pk=None):
    _require_template_admin(request.user)
    tpl = get_object_or_404(EvaluationTemplate, pk=pk) if pk else None
    form = TemplateForm(request.POST or None, instance=tpl)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        if not tpl:
            obj.created_by = request.user
        obj.updated_by = request.user
        obj.save()
        if not tpl:
            EvaluationTemplateVersion.objects.create(template=obj, version=1, notes="Initial draft")
        log_action(request.user, "template.updated" if tpl else "template.created", obj=obj)
        messages.success(request, "Template saved.")
        return redirect("evaluations:builder", pk=obj.pk)
    return render(request, "hr/template_form.html", {
        "form": form, "template_obj": tpl,
        "breadcrumbs": [("Evaluation templates", "evaluations:template_list"), ("Edit" if tpl else "Create template", None)]})


@role_required("ADMIN", "HR")
def template_builder(request, pk):
    tpl = get_object_or_404(EvaluationTemplate, pk=pk)
    version_id = request.GET.get("version")
    version = (get_object_or_404(EvaluationTemplateVersion, pk=version_id, template=tpl) if version_id
               else (tpl.draft_version or tpl.published_version or tpl.latest_version))
    if version is None:
        version = ts.new_draft(tpl, request.user)
    manage = can_manage_templates(request.user)
    rows = [{"name": tc.competency.name, "description": tc.description, "guidance": tc.guidance, "weight": tc.weight,
             "is_mandatory": tc.is_mandatory, "display_order": tc.display_order}
            for tc in version.competencies.select_related("competency")]
    scale = version.rating_scale or {}
    scale_initial = {f"label_{i}": scale.get(str(i), "") for i in range(1, 6)}
    scale_initial["notes"] = version.notes
    if request.method == "POST":
        _require_template_admin(request.user)
        if not version.is_editable:
            messages.error(request, "Published versions are read-only. Create a new draft first.")
            return redirect(f"{request.path}?version={version.pk}")
        formset = CompetencyFormSet(request.POST, prefix="comp")
        scale_form = RatingScaleForm(request.POST, prefix="scale")
        if formset.is_valid() and scale_form.is_valid():
            new_rows = [f.cleaned_data for f in formset.forms
                        if f.cleaned_data and not f.cleaned_data.get("DELETE") and f.cleaned_data.get("name")]
            names = [r["name"].strip().lower() for r in new_rows]
            if len(names) != len(set(names)):
                messages.error(request, "Each competency can appear only once.")
            else:
                new_rows.sort(key=lambda r: (r.get("display_order") or 999))
                ts.save_competency_rows(version, new_rows, request.user)
                version.rating_scale = {str(i): scale_form.cleaned_data[f"label_{i}"] for i in range(1, 6)}
                version.notes = scale_form.cleaned_data["notes"]
                version.save()
                messages.success(request, f"Version {version.version} saved.")
                return redirect(f"{request.path}?version={version.pk}")
    else:
        formset = CompetencyFormSet(initial=rows, prefix="comp")
        scale_form = RatingScaleForm(initial=scale_initial, prefix="scale")
    if not version.is_editable or not manage:
        for f in list(formset.forms) + [scale_form]:
            for field in f.fields.values():
                field.disabled = True
    return render(request, "hr/template_builder.html", {
        "template_obj": tpl, "version": version, "versions": tpl.versions.all(), "formset": formset,
        "scale_form": scale_form, "can_manage": manage, "editable": version.is_editable and manage,
        "duplicate_form": DuplicateForm(initial={"new_name": f"{tpl.name} (copy)"}),
        "breadcrumbs": [("Evaluation templates", "evaluations:template_list"), (tpl.name, None)]})


@role_required("ADMIN", "HR")
@require_POST
def template_new_version(request, pk):
    _require_template_admin(request.user)
    tpl = get_object_or_404(EvaluationTemplate, pk=pk)
    version = ts.new_draft(tpl, request.user)
    messages.success(request, f"Draft version {version.version} ready for editing.")
    return redirect(f"/evaluations/templates/{tpl.pk}/builder/?version={version.pk}")


@role_required("ADMIN", "HR")
@require_POST
def template_publish(request, pk, version_pk):
    _require_template_admin(request.user)
    version = get_object_or_404(EvaluationTemplateVersion, pk=version_pk, template_id=pk)
    try:
        ts.publish(version, request.user)
        messages.success(request, f"Version {version.version} published. Earlier versions are preserved as archived.")
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    return redirect(f"/evaluations/templates/{pk}/builder/?version={version.pk}")


@role_required("ADMIN", "HR")
@require_POST
def template_duplicate(request, pk):
    _require_template_admin(request.user)
    tpl = get_object_or_404(EvaluationTemplate, pk=pk)
    form = DuplicateForm(request.POST)
    if form.is_valid():
        try:
            copy = ts.duplicate(tpl, form.cleaned_data["new_name"], request.user)
            messages.success(request, f"Template duplicated as '{copy.name}'.")
            return redirect("evaluations:builder", pk=copy.pk)
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
    return redirect("evaluations:builder", pk=pk)


@role_required("ADMIN", "HR")
@require_POST
def template_toggle(request, pk):
    _require_template_admin(request.user)
    tpl = get_object_or_404(EvaluationTemplate, pk=pk)
    tpl.is_active = not tpl.is_active
    tpl.updated_by = request.user
    tpl.save()
    log_action(request.user, "template.activated" if tpl.is_active else "template.deactivated", obj=tpl)
    messages.success(request, "Template status updated.")
    return redirect("evaluations:template_list")


# ------------------------------------------------------------------ interviewer evaluation
@interviewer_required
def evaluate(request, assignment_pk):
    from apps.interviews.models import InterviewAssignment

    assignment = get_object_or_404(InterviewAssignment.objects.select_related(
        "application__candidate", "application__requisition", "round", "schedule"), pk=assignment_pk)
    # Only the assigned interviewer may open a reached round.
    from apps.interviews.progression import visible_to_interviewer
    require(visible_to_interviewer(InterviewAssignment.objects.filter(pk=assignment.pk)).exists())
    require(assignment.interviewer_id == request.user.pk and assignment.is_active)
    try:
        feedback = feedback_for_form(assignment)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
        return redirect("interviews:my_assignments")
    if feedback.is_locked:
        messages.info(request, "This feedback has been submitted and is locked.")
        return redirect("evaluations:feedback_detail", pk=feedback.pk)
    form = FeedbackForm(request.POST or None, instance=feedback)
    errors = {}
    ratings_state = {}
    if request.method == "POST":
        ratings = parse_ratings(feedback, request.POST)
        ratings_state = {k: {"rating": v[0], "na": v[1], "remarks": v[2]} for k, v in ratings.items()}
        if form.is_valid():
            submit = request.POST.get("action") == "submit"
            data = {k: v for k, v in form.cleaned_data.items()}
            try:
                if not feedback.pk:
                    feedback = get_or_create_feedback(assignment)
                if str(feedback.version) != request.POST.get("version", "1"):
                    raise FeedbackLocked("This evaluation has changed. Reload it before submitting.")
                errors = save_feedback(feedback, data, ratings, request.user, submit=submit)
            except (FeedbackLocked, ValidationError) as exc:
                messages.error(request, str(exc))
                return redirect("interviews:my_assignments")
            if not errors:
                if submit:
                    return redirect("evaluations:submitted", pk=feedback.pk)
                messages.success(request, "Draft saved. You can continue editing until you submit.")
                return redirect("evaluations:evaluate", assignment_pk=assignment.pk)
            if "schedule" in errors:
                messages.info(request, errors["schedule"])
                assignment.refresh_from_db(fields=["schedule"])
            else:
                messages.error(request, "Please complete the highlighted fields before submitting. Your draft was saved.")
            for field, msg in errors.items():
                if field in form.fields:
                    form.add_error(field, msg)
    elif feedback.pk:
        for r in feedback.ratings.all():
            ratings_state[r.template_competency_id] = {"rating": r.rating, "na": r.rating is None and r.pk is not None,
                                                       "remarks": r.remarks}
    competencies = []
    focus = set(assignment.competencies.values_list("pk", flat=True))
    for tc in feedback.template_version.competencies.select_related("competency"):
        state = ratings_state.get(tc.pk, {})
        competencies.append({"tc": tc, "rating": state.get("rating"), "na": state.get("na", False),
                             "remarks": state.get("remarks", ""), "focus": tc.pk in focus,
                             "rating_error": errors.get(f"rating_{tc.pk}"), "remarks_error": errors.get(f"remarks_{tc.pk}")})
    return render(request, "interviewer/evaluation_form.html", {
        "assignment": assignment, "feedback": feedback, "form": form, "competencies": competencies,
        "scale": feedback.template_version.rating_scale, "general_error": errors.get("__all__"),
        "breadcrumbs": [("My assignments", "interviews:my_assignments"), ("Evaluation", None)]})


@interviewer_required
def submitted(request, pk):
    feedback = get_object_or_404(InterviewFeedback.objects.select_related(
        "assignment__application__candidate", "assignment__round"), pk=pk)
    require(feedback.interviewer_id == request.user.pk and feedback.is_locked)
    assignment = feedback.assignment
    status = assignment.application.stages.filter(round_id=assignment.round_id).values_list("status", flat=True).first()
    return render(request, "interviewer/feedback_submitted.html", {"feedback": feedback, "round_status": status})


@interviewer_required
def history(request):
    qs = InterviewFeedback.objects.filter(interviewer=request.user, status="SUBMITTED").select_related(
        "assignment__application__candidate", "assignment__application__requisition", "assignment__round")
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(assignment__application__candidate__full_name__icontains=q) |
                       Q(assignment__application__requisition__title__icontains=q))
    return render(request, "interviewer/history.html", {
        "page": paginate(request, qs.order_by("-submitted_at")), "q": q,
        "breadcrumbs": [("Submitted assessments", None)]})


@interviewer_required
def feedback_detail(request, pk):
    feedback = get_object_or_404(InterviewFeedback.objects.select_related(
        "assignment__application__candidate", "assignment__application__requisition", "assignment__round",
        "interviewer", "template_version"), pk=pk)
    app = feedback.assignment.application
    is_owner = feedback.interviewer_id == request.user.pk
    reviewer = can_review_application(request.user, app)
    require(is_owner or reviewer)
    if not reviewer and feedback.status != "SUBMITTED" and is_owner:
        return redirect("evaluations:evaluate", assignment_pk=feedback.assignment_id)
    from apps.interviews import progression as flow
    stage = flow.current(app)
    can_correct = (stage and stage.round_id == feedback.assignment.round_id and
                   stage.status == flow.R.FEEDBACK_PENDING and flow.can_decide(request.user, stage))
    ratings = feedback.ratings.select_related("template_competency__competency")
    return render(request, "interviewer/feedback_detail.html", {
        "feedback": feedback, "ratings": ratings, "application": app, "reviewer": reviewer,
        "can_correct": can_correct, "show_internal": reviewer or is_owner, "reopen_form": ReopenForm(),
        "revisions": feedback.revisions.all() if reviewer else [],
        "breadcrumbs": [("Feedback", "interviews:feedback_tracking" if reviewer else "evaluations:history"),
                        (str(app.candidate), None)]})


@role_required("ADMIN", "HR", "PANEL_LEAD")
@require_POST
def reopen(request, pk):
    feedback = get_object_or_404(InterviewFeedback, pk=pk)
    app = feedback.assignment.application
    require(can_review_application(request.user, app))
    if has_role(request.user, "PANEL_LEAD") and not request.user.can_approve_assessments:
        raise PermissionDenied
    form = ReopenForm(request.POST)
    if form.is_valid():
        try:
            reopen_feedback(feedback, request.user, form.cleaned_data["reason"])
            messages.success(request, "Feedback reopened for correction. The interviewer has been notified.")
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
    else:
        messages.error(request, "A correction reason of at least 10 characters is required.")
    nxt = request.POST.get("next", "")
    if nxt and url_has_allowed_host_and_scheme(nxt, {request.get_host()}):
        return redirect(nxt)
    return redirect("evaluations:feedback_detail", pk=pk)
