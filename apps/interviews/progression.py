"""The application row serializes writes for one candidate/requisition.

Call lock_stage inside atomic(). SQLite takes the write lock at BEGIN IMMEDIATE.
Round state and the older registration/report lifecycle are separate.
"""
from django.conf import settings
from django.db import transaction
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.urls import reverse

from apps.audit.services import log_action
from apps.candidates.models import CandidateApplication
from apps.candidates import workflow
from apps.core.permissions import can_approve, can_review_application, require
from apps.notifications.services import hr_users, notify, queue_email

from .models import CandidateRound, RoundDecision

R = CandidateRound.Status
S = CandidateApplication.Status
ASSIGNABLE = (R.READY, R.ASSIGNED)
SCHEDULABLE = (R.IN_PROGRESS, R.ASSIGNED, R.SCHEDULED, R.CANCELLED, R.REASSESSMENT)
EVALUABLE = (R.SCHEDULED, R.IN_PROGRESS, R.FEEDBACK_PENDING, R.CLARIFICATION, R.REASSESSMENT)
REVIEWABLE = (R.AWAITING_APPROVAL, R.ON_HOLD)
CLOSED = (R.APPROVED, R.REJECTED)


def initialize(app, user):
    rounds = list(app.requisition.rounds.filter(is_active=True).select_related("template_version"))
    if not rounds or app.stages.exists() or not app.is_registered:
        raise ValidationError("Registration needs a configured interview process and a new application.")
    for position, rnd in enumerate(rounds, 1):
        if rnd.sequence != position or rnd.legacy_conflict:
            raise ValidationError("HR must resolve the interview sequence before registration.")
        if not rnd.template_version_id:
            rnd.template_version = app.requisition.evaluation_template.published_version
            rnd.save(update_fields=["template_version"])
        if (not rnd.template_version or rnd.template_version.status == "DRAFT"
                or not rnd.template_version.competencies.exists() or not rnd.name.strip()):
            raise ValidationError("Every round needs a published competency matrix.")
    CandidateRound.objects.bulk_create([
        CandidateRound(application=app, round=rnd, status=R.LOCKED if i else R.READY,
                       opened_at=None if i else timezone.now()) for i, rnd in enumerate(rounds)])
    app.interview_status = "ACTIVE"
    app.save(update_fields=["interview_status"])
    log_action(user, "round.initialized", obj=app, detail={"rounds": len(rounds), "from": "PENDING", "to": "ACTIVE"})


def current(app):
    if app.interview_status != "ACTIVE" or app.status in workflow.PASSIVE_STATUSES:
        return None
    return app.stages.filter(opened_at__isnull=False, finished_at__isnull=True).select_related("round").first()


def lock_stage(application_id, round_id, allowed):
    app = CandidateApplication.objects.select_for_update().get(pk=application_id)
    stage = current(app)
    if (not stage or stage.round_id != round_id or stage.status not in allowed or not stage.round.is_active
            or stage.round.requisition_id != app.requisition_id):
        raise ValidationError("This action is unavailable. Check the current round, approvals and candidate status.")
    prior = app.stages.filter(round__sequence__lt=stage.round.sequence, status=R.APPROVED,
                              decisions__status=R.APPROVED)
    if prior.count() != stage.round.sequence - 1:
        raise ValidationError("All previous rounds must be approved.")
    return stage


def can_decide(user, stage):
    if not (can_approve(user) and can_review_application(user, stage.application)):
        return False
    role = stage.round.approval_role
    if role != "EITHER" and role != ("HR" if user.is_hr else "PANEL_LEAD"):
        return False
    return not stage.application.assignments.filter(round=stage.round, interviewer=user).exists()


def panel(stage):
    return stage.application.assignments.filter(round=stage.round, is_active=True).select_related(
        "feedback", "interviewer", "schedule")


def complete(stage):
    members = list(panel(stage))
    return len(members) >= stage.round.required_interviewers and all(
        a.feedback_status == "SUBMITTED" and a.feedback.interviewer_id == a.interviewer_id
        and a.feedback.template_version_id == stage.round.template_version_id
        and a.schedule_id and a.schedule.status == "COMPLETED"
        and a.schedule.application_id == stage.application_id and a.schedule.round_id == stage.round_id
        for a in members)


def change(stage, status, user, action, reason=""):
    old = stage.status
    stage.status = status
    stage.revision += 1
    if status == R.READY:
        stage.opened_at = timezone.now()
    if status in CLOSED:
        stage.finished_at = timezone.now()
    stage.save()
    log_action(user, action, obj=stage, application=stage.application,
               detail={"from": old, "to": status, "reason": reason, "revision": stage.revision})


def announce(stage, title):
    app = stage.application
    recipients = list(hr_users())
    if app.panel_lead_id and app.panel_lead not in recipients:
        recipients.append(app.panel_lead)
    link = reverse("candidates:detail", args=[app.pk])
    notify(recipients, "APPROVAL", f"{title} · {app.candidate.display_name}", str(stage.round), link)
    for recipient in recipients:
        if recipient.is_active:
            queue_email("round_update", recipient.email,
                        {"event": title, "round": str(stage.round), "candidate": app.candidate.display_name,
                         "link": settings.APP_BASE_URL + link}, related=stage,
                        dedupe_key=f"round:{stage.pk}:{stage.revision}:{recipient.pk}")


def sync(stage, user):
    """Called under the application lock after assignment, scheduling or feedback changes."""
    members = list(panel(stage))
    scheduled = members and members[0].schedule
    if complete(stage):
        target = R.AWAITING_APPROVAL
    elif stage.status in (R.REASSESSMENT, R.CLARIFICATION):
        target = stage.status
    elif scheduled and scheduled.status == "CANCELLED":
        target = R.CANCELLED
    elif any(a.feedback_status == "SUBMITTED" for a in members):
        target = R.FEEDBACK_PENDING
    elif any(a.feedback_obj for a in members) and scheduled:
        target = R.IN_PROGRESS
    elif scheduled:
        target = R.FEEDBACK_PENDING if scheduled.status == "COMPLETED" else R.SCHEDULED
    else:
        target = R.ASSIGNED if members else R.READY
    if target != stage.status:
        change(stage, target, user, "round.status_changed")
        if target == R.AWAITING_APPROVAL:
            announce(stage, "All mandatory feedback submitted · awaiting round approval")
        if target == R.FEEDBACK_PENDING:
            for a in members:
                if a.feedback_status != "SUBMITTED":
                    notify(a.interviewer, "FEEDBACK", f"Feedback pending · {stage.round}",
                           stage.application.candidate.display_name, reverse("evaluations:evaluate", args=[a.pk]))
    lifecycle = {R.ASSIGNED: S.INTERVIEW_ASSIGNED, R.SCHEDULED: S.INTERVIEW_SCHEDULED,
                 R.CANCELLED: S.INTERVIEW_CANCELLED, R.READY: S.REGISTERED}
    workflow.transition(stage.application, lifecycle.get(target, S.EVALUATION_IN_PROGRESS), user, str(stage.round))


def eligible(app):
    """Fail closed on incomplete, ambiguous or inconsistent histories."""
    if not app.report_eligible or app.status in (S.WITHDRAWN, S.ON_HOLD):
        return False
    stages = list(app.stages.select_related("round"))
    if not stages or len(stages) != app.requisition.rounds.filter(is_active=True).count():
        return False
    rejected = False
    for i, stage in enumerate(stages, 1):
        if stage.round.sequence != i or stage.round.requisition_id != app.requisition_id or not stage.round.is_active:
            return False
        if rejected:
            if stage.status != R.NOT_CONDUCTED:
                return False
        elif stage.status not in CLOSED or not stage.decisions.filter(status=stage.status).exists() or not complete(stage):
            return False
        else:
            rejected = stage.status == R.REJECTED
    return rejected == (app.interview_status == "REJECTED")


@transaction.atomic
def decide(stage, user, status, justification, *, confirm=False, instructions="", target=None,
           customer_summary="", revision=None):
    from apps.evaluations.services import _revise
    from apps.assessments.services import prepare_final

    expected = stage.revision if revision is None else revision
    stage = lock_stage(stage.application_id, stage.round_id, REVIEWABLE)
    require(can_decide(user, stage))
    app = stage.application
    if stage.revision != expected:
        raise ValidationError("The round changed. Reload before deciding.")
    if not justification.strip() or not complete(stage):
        raise ValidationError("A justification and all mandatory evaluations are required.")
    valid = (R.AWAITING_APPROVAL,) if stage.status == R.ON_HOLD else (
        R.APPROVED, R.REJECTED, R.ON_HOLD, R.CLARIFICATION, R.REASSESSMENT)
    if status not in valid:
        raise ValidationError("Resume a held review before deciding. Choose an available decision.")
    if status == R.REJECTED and confirm is not True:
        raise ValidationError("Confirm termination of the interview process.")
    old = stage.status
    if status in (R.CLARIFICATION, R.REASSESSMENT):
        if not instructions.strip():
            raise ValidationError("Provide separate instructions to share with the interviewer.")
        tasks = panel(stage)
        if status == R.CLARIFICATION and target:
            tasks = tasks.filter(pk=target)
        if not tasks.exists():
            raise ValidationError("Choose an interviewer from this round.")
        for task in tasks:
            _revise(task.feedback, user, instructions, status == R.REASSESSMENT)
        if status == R.REASSESSMENT:
            tasks.update(schedule=None, reminder_count=0)
        else:
            from datetime import timedelta
            tasks.update(feedback_due_at=timezone.now() + timedelta(hours=stage.round.feedback_hours or 24),
                         reminder_count=0)
    change(stage, status, user, f"round.{status.lower()}", justification)
    RoundDecision.objects.create(stage=stage, reviewer=user, previous_status=old, status=status,
                                 revision=stage.revision, justification=justification.strip(),
                                 customer_summary=customer_summary.strip() if status in CLOSED else "")
    if status not in CLOSED:
        announce(stage, stage.get_status_display())
        return stage

    subsequent = app.stages.filter(round__sequence__gt=stage.round.sequence).select_related("round")
    if status == R.APPROVED:
        if not stage.round.is_final:
            following = subsequent.filter(round__sequence=stage.round.sequence + 1, status=R.LOCKED).first()
            if not following:
                raise ValidationError("Missing or inconsistent next round. Contact HR.")
            change(following, R.READY, user, "round.unlocked")
            workflow.transition(app, S.REGISTERED, user, "Next round ready for assignment")
            announce(following, f"Round {stage.round.sequence} approved · next round unlocked")
            return stage
        app.interview_status = "COMPLETED"
        announce(stage, "Final round approved")
    else:
        app.interview_status = "REJECTED"
        for later in subsequent:
            change(later, R.NOT_CONDUCTED, user, "round.not_conducted", justification)
        future = {"round__sequence__gt": stage.round.sequence}
        for sched in app.schedules.filter(status="SCHEDULED", **future):
            sched.status = "CANCELLED"
            sched.cancel_reason = "Interview process terminated"
            sched.updated_by = user
            sched.save()
            log_action(user, "interview.cancelled", obj=sched, application=app,
                       detail={"from": "SCHEDULED", "to": "CANCELLED", "reason": justification})
        cancelled = app.assignments.filter(is_active=True, **future).update(
            is_active=False, deactivated_reason="Interview process terminated", updated_by=user)
        log_action(user, "interview.terminated", obj=app, detail={"from": "ACTIVE", "to": "REJECTED",
                   "round": str(stage.round), "reason": justification, "cancelled_tasks": cancelled})
        announce(stage, "Candidate rejected · interview process terminated")
    app.save(update_fields=["interview_status", "updated_at"])
    workflow.transition(app, S.ASSESSMENT_COMPLETED, user, str(stage.round))
    prepare_final(app, user)
    return stage


def timeline(app, user):
    stages = list(app.stages.select_related("round").prefetch_related("decisions__reviewer"))
    tasks = list(app.assignments.filter(is_active=True).select_related("interviewer", "feedback", "schedule"))
    active = current(app)
    for stage in stages:
        stage.members = [a for a in tasks if a.round_id == stage.round_id]
        stage.can_review = (stage.status in REVIEWABLE and active and stage.pk == active.pk
                            and can_decide(user, stage))
    approved = sum(s.status == R.APPROVED for s in stages)
    return {"stages": stages, "active_stage": active, "approved_count": approved,
            "can_assign": active and active.status in ASSIGNABLE,
            "can_schedule": active and active.status in SCHEDULABLE and
                            can_book(active, tasks)}


def can_book(stage, tasks):
    members = [a for a in tasks if a.round_id == stage.round_id]
    return (len(members) >= stage.round.required_interviewers and
            not any(a.schedule_id and a.schedule.status == "COMPLETED" for a in members))


def visible_to_interviewer(qs):
    from django.db.models import Exists, OuterRef, Q
    reached = CandidateRound.objects.filter(application_id=OuterRef("application_id"), round_id=OuterRef("round_id"),
                                            opened_at__isnull=False)
    return qs.filter(Exists(reached) | Q(application__interview_status="REVIEW"))


def actionable(qs):
    """Assignments or schedules belonging to a live, open round only."""
    from django.db.models import Exists, OuterRef
    stages = CandidateRound.objects.filter(application_id=OuterRef("application_id"), round_id=OuterRef("round_id"),
                                           status__in=EVALUABLE + (R.ASSIGNED,), application__interview_status="ACTIVE")
    return qs.filter(Exists(stages)).exclude(application__status__in=workflow.PASSIVE_STATUSES)
