"""Evaluation engine: feedback drafts, validation, submission locking and authorised reopening."""
from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.interviews import progression as flow
from apps.core.permissions import require
from apps.audit.services import log_action
from apps.notifications.services import hr_users, notify, queue_email

from .models import Recommendation, ProgressRecommendation, TEXT_FIELDS, CompetencyRating, FeedbackRevision, InterviewFeedback

# Proposed defaults (require FlexC approval) – adjust here.
MIN_TEXT_LENGTH = 15                  # minimum characters in each mandatory text field
EVIDENCE_REQUIRED_FOR = {1, 2, 5}     # competency ratings that must carry an evidence remark
OVERALL_FIELDS = ["overall_technical", "hands_on", "communication", "role_suitability"]


class FeedbackLocked(Exception):
    pass


def feedback_for_form(assignment):
    fb = assignment.feedback_obj
    if fb and fb.is_locked:
        return fb
    stage = flow.current(assignment.application)
    if (not stage or not assignment.is_active or stage.round_id != assignment.round_id
            or stage.status not in flow.EVALUABLE or not assignment.schedule_id
            or assignment.schedule.status == "CANCELLED"):
        raise ValidationError("Evaluation requires an active assignment and an interview schedule.")
    return fb or InterviewFeedback(assignment=assignment, interviewer=assignment.interviewer,
                                   template_version=stage.round.template_version)


@transaction.atomic
def get_or_create_feedback(assignment):
    stage = flow.lock_stage(assignment.application_id, assignment.round_id, flow.EVALUABLE)
    assignment = flow.panel(stage).filter(pk=assignment.pk).first()
    if not assignment:
        raise ValidationError("This assignment is no longer active.")
    fb = feedback_for_form(assignment)
    if not fb.pk:
        fb.save()
    return fb


def parse_ratings(feedback: InterviewFeedback, post) -> dict:
    """Return {template_competency_id: (rating|None, remarks)} from POST data."""
    result = {}
    for tc in feedback.template_version.competencies.all():
        raw = (post.get(f"rating_{tc.pk}") or "").strip()
        rating = None
        if raw and raw.upper() != "NA":
            try:
                rating = int(raw)
            except ValueError:
                rating = None
            if rating is not None and not 1 <= rating <= 5:
                rating = None
        result[tc.pk] = (rating, raw.upper() == "NA", (post.get(f"remarks_{tc.pk}") or "").strip()[:4000])
    return result


def validate_for_submission(feedback: InterviewFeedback, ratings: dict) -> dict:
    """Return a dict of errors ({field_or_competency: message}). Empty dict = valid."""
    errors = {}
    for tc in feedback.template_version.competencies.select_related("competency"):
        rating, is_na, remarks = ratings.get(tc.pk, (None, False, ""))
        if rating is None and not is_na:
            errors[f"rating_{tc.pk}"] = "Select a rating or N/A."
        elif rating is None and is_na and tc.is_mandatory:
            errors[f"rating_{tc.pk}"] = "This competency is mandatory and cannot be N/A."
        elif rating in EVIDENCE_REQUIRED_FOR and len(remarks) < MIN_TEXT_LENGTH:
            errors[f"remarks_{tc.pk}"] = "Provide evidence for this rating (at least 15 characters)."
    if not any(r[0] is not None for r in ratings.values()):
        errors["__all__"] = "At least one competency must be rated."
    for field in OVERALL_FIELDS:
        if getattr(feedback, field) in (None, ""):
            errors[field] = "Required."
    for field in TEXT_FIELDS:
        if len((getattr(feedback, field) or "").strip()) < MIN_TEXT_LENGTH:
            errors[field] = f"Required (at least {MIN_TEXT_LENGTH} characters of evidence-based detail)."
    if not feedback.recommendation:
        errors["recommendation"] = "Select a recommendation."
    return errors


@transaction.atomic
def save_feedback(feedback: InterviewFeedback, cleaned: dict, ratings: dict, user, submit: bool = False) -> dict:
    """Save a draft or submit. Returns validation errors (submit only); on errors nothing is locked."""
    if feedback.interviewer_id != user.pk or not user.is_active or not user.is_interviewer_role:
        raise FeedbackLocked("Only the assigned interviewer can edit this feedback.")
    a = feedback.assignment
    try:
        stage = flow.lock_stage(a.application_id, a.round_id, flow.EVALUABLE)
    except ValidationError as exc:
        raise FeedbackLocked(exc.messages[0]) from exc
    a = flow.panel(stage).filter(pk=a.pk, interviewer=user).first()
    if (not a or not a.schedule_id or a.schedule.status not in ("SCHEDULED", "COMPLETED") or
            a.schedule.application_id != stage.application_id or a.schedule.round_id != stage.round_id):
        raise FeedbackLocked("A current scheduled interview is required.")
    fb = InterviewFeedback.objects.select_for_update().get(pk=feedback.pk, assignment=a)
    if fb.version != feedback.version or fb.template_version_id != stage.round.template_version_id:
        raise FeedbackLocked("The evaluation changed. Reload before editing.")
    choices = Recommendation if stage.round.is_final else ProgressRecommendation
    if cleaned.get("recommendation") and cleaned["recommendation"] not in choices.values:
        raise FeedbackLocked("Select a valid recommendation for this round.")
    from .forms import FeedbackForm
    if set(cleaned) - set(FeedbackForm.Meta.fields) or set(ratings) - set(
            fb.template_version.competencies.values_list("pk", flat=True)):
        raise FeedbackLocked("Unexpected evaluation fields or competencies.")
    if any(v is not None and v not in range(1, 6) for v, _, _ in ratings.values()) or any(
            cleaned.get(k) is not None and cleaned[k] not in range(1, 6) for k in OVERALL_FIELDS):
        raise FeedbackLocked("Ratings must be between 1 and 5.")
    if fb.status == InterviewFeedback.Status.SUBMITTED:
        raise FeedbackLocked("Submitted feedback is locked.")
    if fb.interviewer_id != user.pk:
        raise FeedbackLocked("Only the assigned interviewer can edit this feedback.")
    for key, value in cleaned.items():
        setattr(fb, key, value)
    for tc_id, (rating, _is_na, remarks) in ratings.items():
        CompetencyRating.objects.update_or_create(feedback=fb, template_competency_id=tc_id,
                                                  defaults={"rating": rating, "remarks": remarks})
    # Use the schedule read under the application lock, including any reschedule.
    errors = {}
    if submit and a.schedule.status == "SCHEDULED" and not a.schedule.has_started:
        errors["schedule"] = (
            f"Draft saved. This interview starts at {a.schedule.start_at:%H:%M on %d %b %Y} "
            f"({a.schedule.time_zone}). Submit once you finish the interview."
        )
    elif submit:
        errors = validate_for_submission(fb, ratings)
    old_status = fb.status
    submitted = submit and not errors
    if submitted:
        fb.status = InterviewFeedback.Status.SUBMITTED
        fb.submitted_at = timezone.now()
    fb.save()
    feedback.__dict__.update(fb.__dict__)
    app = fb.assignment.application
    if submitted:
        # The first valid submission confirms the shared interview took place.
        # sync() still requires every panel member's feedback before review.
        if a.schedule.status == "SCHEDULED":
            a.schedule.status = "COMPLETED"
            a.schedule.updated_by = user
            a.schedule.save(update_fields=["status", "updated_by", "updated_at"])
            log_action(user, "interview.completed", obj=a.schedule, application=app,
                       detail={"from": "SCHEDULED", "to": "COMPLETED", "source": "feedback",
                               "feedback_id": fb.pk, "round": str(a.round)})
        log_action(user, "feedback.submitted", obj=fb, application=app, detail={"version": fb.version,
                   "from": old_status, "to": fb.status, "round": str(stage.round)})
        link = reverse("evaluations:feedback_detail", args=[fb.pk])
        notify(hr_users(), "FEEDBACK", f"Feedback submitted: {app.candidate.display_name}",
               f"{user} submitted {fb.assignment.round} feedback.", link)
        for hr in hr_users():
            queue_email("feedback_submitted", hr.email, {
                "candidate": app.candidate.display_name, "interviewer": str(user), "round": fb.assignment.round.name,
                "link": settings.APP_BASE_URL + link}, dedupe_key=f"fb-submitted:{fb.pk}:{fb.version}:{hr.pk}")
    else:
        log_action(user, "feedback.draft_saved", obj=fb, application=app)
    flow.sync(stage, user)
    return errors


@transaction.atomic
def reopen_feedback(feedback: InterviewFeedback, user, reason: str) -> InterviewFeedback:
    """A reviewer may request an early correction while other panel submissions are pending."""
    if not reason or len(reason.strip()) < 10:
        raise ValidationError("A correction reason of at least 10 characters is required.")
    a = feedback.assignment
    stage = flow.lock_stage(a.application_id, a.round_id, (flow.R.FEEDBACK_PENDING,))
    require(flow.can_decide(user, stage))
    if not flow.panel(stage).filter(pk=a.pk).exists():
        raise ValidationError("This assignment is inactive.")
    return _revise(feedback, user, reason)


def _revise(feedback, user, reason, reassess=False):
    fb = InterviewFeedback.objects.select_for_update().get(pk=feedback.pk)
    if fb.status != InterviewFeedback.Status.SUBMITTED:
        raise ValidationError("Only submitted feedback can be reopened.")
    FeedbackRevision.objects.create(feedback=fb, version=fb.version, snapshot=fb.snapshot(), reason=reason.strip(),
                                    created_by=user)
    fb.status = InterviewFeedback.Status.REOPENED
    fb.version += 1
    fb.reopen_reason = reason.strip()
    fb.submitted_at = None
    if reassess:
        for field in OVERALL_FIELDS:
            setattr(fb, field, None)
        for field in TEXT_FIELDS + ["internal_comments", "recommendation"]:
            setattr(fb, field, "")
        fb.ratings.all().delete()
    fb.save()
    app = fb.assignment.application
    link = reverse("evaluations:evaluate", args=[fb.assignment_id])
    notify(fb.interviewer, "FEEDBACK", f"{'Reassessment' if reassess else 'Clarification'} requested: {app.candidate.display_name}", reason.strip(), link)
    queue_email("correction_requested", fb.interviewer.email, {
        "candidate": app.candidate.display_name, "reason": reason.strip(), "round": fb.assignment.round.name,
        "link": settings.APP_BASE_URL + link}, dedupe_key=f"fb-reopen:{fb.pk}:{fb.version}")
    log_action(user, "feedback.reopened", obj=fb, application=app, detail={"reason": reason.strip(),
               "from": "SUBMITTED", "to": fb.status, "new_version": fb.version})
    return fb
