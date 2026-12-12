"""Assessment workflow: consolidation lifecycle, human approval and invalidation."""
from __future__ import annotations

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.interviews.progression import eligible
from apps.audit.services import log_action
from apps.candidates import workflow
from apps.core.permissions import can_approve, can_review_application
from apps.notifications.services import approver_users, hr_users, notify, queue_email

from .consolidation import consolidate
from .models import AssessmentApproval, ConsolidatedAssessment, FinalRecommendation

S = workflow.S


def get_current(application, refresh: bool = True) -> ConsolidatedAssessment:
    current = application.assessments.filter(is_current=True).first()
    if current is None:
        last = application.assessments.order_by("-version").values_list("version", flat=True).first() or 0
        current = ConsolidatedAssessment.objects.create(application=application, version=last + 1,
                                                        data=consolidate(application))
        return current
    if refresh and current.status != ConsolidatedAssessment.Status.APPROVED:
        current.data = consolidate(application)
        current.save(update_fields=["data", "updated_at"])
    return current


@transaction.atomic
def prepare_final(application, user):
    if not eligible(application):
        raise ValidationError("The interview process is incomplete.")
    status = application.status
    assessment = get_current(application)
    if assessment.data.get("is_complete") and status == S.ASSESSMENT_COMPLETED:
        assessment.status = ConsolidatedAssessment.Status.AWAITING_APPROVAL
        assessment.save(update_fields=["status", "updated_at"])
        workflow.transition(application, S.AWAITING_APPROVAL, user, "Interview outcome recorded")
        link = reverse("assessments:consolidated", args=[application.pk])
        name = application.candidate.display_name
        recipients = list(approver_users(application))
        notify(recipients, "APPROVAL", f"Assessment ready for approval: {name}",
               "Interview process finished. Review the final assessment for report preparation.", link)
        for u in recipients:
            queue_email("assessment_ready", u.email, {"candidate": name, "position": application.requisition.title,
                                                      "link": settings.APP_BASE_URL + link},
                        dedupe_key=f"assess-ready:{assessment.pk}:{u.pk}")
        log_action(user, "assessment.ready_for_approval", obj=assessment, application=application)


def build_snapshot(assessment: ConsolidatedAssessment, final: FinalRecommendation, user) -> dict:
    app = assessment.application
    cand = app.candidate
    req = app.requisition
    data = assessment.data
    dates = sorted({i["interview_date"] for i in data.get("interviewers", []) if i.get("interview_date")})
    return {
        "rounds": [{key: row[key] for key in ("name", "status", "score", "customer_summary", "competencies")
                    if key in row} for row in data.get("rounds", [])],
        "conducted": data.get("conducted"), "approved": data.get("approved"),
        "rejection_stage": data.get("rejection_stage"),
        "resume_id": getattr(app.current_resume, "pk", None),
        "assessment_version": assessment.version,
        "approved_at": timezone.now().isoformat(),
        "approved_by": str(user),
        "candidate": {"name": cand.display_name, "email": cand.email, "reference": app.reference,
                      "total_experience": str(cand.total_experience_years or ""),
                      "relevant_experience": str(app.relevant_experience_years or ""),
                      "current_company": cand.current_company, "current_designation": cand.current_designation,
                      "skills": cand.technical_skills},
        "position": {"title": req.title, "code": req.code, "customer": req.customer.name, "role": req.job_role.name},
        "interview_dates": dates,
        "competencies": [{"name": c["name"], "average": c["average"], "count": c["count"], "weight": c["weight"]}
                         for c in data.get("competencies", [])],
        "weighted_overall": data.get("weighted_overall"),
        "coverage": data.get("coverage"),
        "final": {
            "overall_technical": str(final.overall_technical), "hands_on": str(final.hands_on),
            "communication": str(final.communication), "role_suitability": str(final.role_suitability),
            "profile_summary": final.profile_summary, "approved_strengths": final.approved_strengths,
            "approved_improvements": final.approved_improvements, "recommendation": final.recommendation,
            "recommendation_label": final.get_recommendation_display(),
            "customer_recommendation": final.customer_recommendation,
        },
    }


@transaction.atomic
def approve(assessment: ConsolidatedAssessment, user, final_data: dict) -> ConsolidatedAssessment:
    app = workflow.CandidateApplication.objects.select_for_update().get(pk=assessment.application_id)
    if not (can_approve(user) and can_review_application(user, app)):
        raise PermissionDenied
    if app.assignments.filter(interviewer=user, feedback__status="SUBMITTED").exists():
        raise PermissionDenied
    if not eligible(app) or app.status != S.AWAITING_APPROVAL:
        raise ValidationError("A terminal round decision is required before final approval.")
    if app.interview_status == "REJECTED" and final_data.get("recommendation") != "REJECT":
        raise ValidationError("A terminated interview requires a rejection recommendation and customer explanation.")
    if len(final_data.get("justification", "").strip()) < 20 or not final_data.get("customer_recommendation", "").strip():
        raise ValidationError("Provide a justification and customer-facing explanation.")
    assessment = ConsolidatedAssessment.objects.select_for_update().get(pk=assessment.pk, application=app)
    if not assessment.is_current or assessment.status == ConsolidatedAssessment.Status.APPROVED:
        raise ValidationError("This assessment is already approved or no longer current.")
    assessment.data = consolidate(app)
    if not assessment.data.get("is_complete"):
        raise ValidationError("All assigned interviewer feedback must be submitted before approval.")
    final, _ = FinalRecommendation.objects.update_or_create(assessment=assessment,
                                                            defaults={**final_data, "prepared_by": user})
    final.full_clean()
    snapshot = build_snapshot(assessment, final, user)
    assessment.status = ConsolidatedAssessment.Status.APPROVED
    assessment.approved_snapshot = snapshot
    assessment.approved_at = timezone.now()
    assessment.approved_by = user
    assessment.save()
    AssessmentApproval.objects.create(assessment=assessment, action=AssessmentApproval.Action.APPROVED, user=user,
                                      comment=final.justification, snapshot=snapshot)
    workflow.transition(app, S.APPROVED, user, f"Final recommendation: {final.get_recommendation_display()}")
    link = reverse("candidates:detail", args=[app.pk])
    notify(hr_users(), "APPROVAL", f"Assessment approved: {app.candidate.display_name}",
           f"{final.get_recommendation_display()} – approved by {user}.", link)
    for u in hr_users():
        queue_email("assessment_approved", u.email, {"candidate": app.candidate.display_name,
                                                     "recommendation": final.get_recommendation_display(),
                                                     "approver": str(user), "link": settings.APP_BASE_URL + link},
                    dedupe_key=f"assess-approved:{assessment.pk}:{u.pk}")
    log_action(user, "assessment.approved", obj=assessment, application=app,
               detail={"recommendation": final.recommendation, "version": assessment.version,
                       "from": "AWAITING_APPROVAL", "to": "APPROVED", "reason": final.justification})
    return assessment


@transaction.atomic
def invalidate_for_application(application, user, reason: str, back_to=None) -> ConsolidatedAssessment | None:
    """Invalidate the current approval (if any) and reports; start a new assessment version."""
    current = application.assessments.select_for_update().filter(is_current=True).first()
    if current is None:
        return None
    was_approved = current.status == ConsolidatedAssessment.Status.APPROVED
    current.is_current = False
    current.status = ConsolidatedAssessment.Status.INVALIDATED
    current.save(update_fields=["is_current", "status", "updated_at"])
    current.approvals.update(is_valid=False)
    AssessmentApproval.objects.create(assessment=current, action=AssessmentApproval.Action.INVALIDATED, user=user,
                                      comment=reason, is_valid=False)
    from apps.reports.models import GeneratedReport
    GeneratedReport.objects.filter(application=application, status="VALID").update(status="INVALIDATED")
    new = ConsolidatedAssessment.objects.create(application=application, version=current.version + 1,
                                                data=consolidate(application))
    target = back_to or S.EVALUATION_IN_PROGRESS
    if back_to == S.AWAITING_APPROVAL and new.data.get("is_complete"):
        new.status = ConsolidatedAssessment.Status.AWAITING_APPROVAL
        new.save(update_fields=["status"])
    workflow.safe_transition(application, target, user, reason)
    log_action(user, "assessment.invalidated", obj=current, application=application,
               detail={"reason": reason, "was_approved": was_approved})
    return new


@transaction.atomic
def reopen_assessment(assessment: ConsolidatedAssessment, user, reason: str):
    app = workflow.CandidateApplication.objects.select_for_update().get(pk=assessment.application_id)
    assessment.refresh_from_db()
    if app.assignments.filter(interviewer=user, feedback__status="SUBMITTED").exists():
        raise PermissionDenied
    if not eligible(app):
        raise ValidationError("Manual review is required before reopening historical assessments.")
    if not (can_approve(user) and can_review_application(user, app)):
        raise PermissionDenied
    if assessment.status != ConsolidatedAssessment.Status.APPROVED or not assessment.is_current:
        raise ValidationError("Only the current approved assessment can be reopened.")
    if len((reason or "").strip()) < 10:
        raise ValidationError("A reason of at least 10 characters is required.")
    new = invalidate_for_application(app, user, f"Approval reopened: {reason.strip()}", back_to=S.AWAITING_APPROVAL)
    AssessmentApproval.objects.create(assessment=assessment, action=AssessmentApproval.Action.REOPENED, user=user,
                                      comment=reason.strip(), is_valid=False)
    return new
