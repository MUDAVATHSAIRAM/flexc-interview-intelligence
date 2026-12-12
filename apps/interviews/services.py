"""Interview assignment, scheduling, reminders and rule-based interviewer recommendations."""
from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.urls import reverse
from django.utils import timezone

from apps.audit.services import log_action
from apps.core.permissions import has_role, require
from . import progression as flow
from apps.notifications.services import notify, queue_email

from .models import InterviewAssignment, InterviewSchedule


def workload_queryset():
    from apps.accounts.models import User
    return User.objects.filter(role__in=["INTERVIEWER", "PANEL_LEAD"]).annotate(
        active_count=Count("assignments", filter=Q(assignments__is_active=True) & (
            Q(assignments__feedback__isnull=True) | ~Q(assignments__feedback__status="SUBMITTED")), distinct=True),
        completed_count=Count("assignments", filter=Q(assignments__feedback__status="SUBMITTED"), distinct=True),
    )


def recommend_interviewers(application, limit: int = 5) -> list[dict]:
    """Score = skill overlap with requisition × 2 − current workload. Rule-based only."""
    req_skills = {s.lower() for s in application.requisition.skills_list} | {
        s.lower() for s in application.candidate.skills_list}
    role_tokens = set(application.requisition.job_role.name.lower().replace("/", " ").split())
    results = []
    for user in workload_queryset().filter(is_active=True).prefetch_related("expertise"):
        skills = [e.skill for e in user.expertise.all()]
        overlap = [s for s in skills if s.lower() in req_skills or any(t in s.lower() for t in role_tokens if len(t) > 2)]
        score = len(overlap) * 2 - user.active_count
        results.append({"user": user, "score": score, "matches": overlap, "workload": user.active_count})
    results.sort(key=lambda r: (-r["score"], r["workload"], str(r["user"])))
    return results[:limit]


@transaction.atomic
def create_assignments(application, *, round_obj, interviewers, due_at, competencies=None, user=None) -> list:
    require(has_role(user, "HR", "ADMIN"))
    stage = flow.lock_stage(application.pk, round_obj.pk, flow.ASSIGNABLE)
    round_obj = stage.round
    if not due_at or due_at <= timezone.now():
        raise ValidationError("Set a future feedback deadline.")
    if any(tc.version_id != round_obj.template_version_id for tc in competencies or []):
        raise ValidationError("Choose competencies from this round's template.")
    created = _assign(stage, interviewers, due_at, competencies, user)
    flow.sync(stage, user)
    return created


def _assign(stage, interviewers, due_at, competencies, user):
    application, round_obj = stage.application, stage.round
    created = []
    for interviewer in interviewers:
        if (stage.round.approval_role == "PANEL_LEAD" and interviewer.pk == stage.application.panel_lead_id):
            raise ValidationError("The assigned Panel Lead must remain independent for this review.")
        if not interviewer.is_active or interviewer.role not in ("INTERVIEWER", "PANEL_LEAD"):
            raise ValidationError(f"{interviewer} is not an active interviewer.")
        if InterviewAssignment.objects.filter(application=application, round=round_obj, interviewer=interviewer,
                                              is_active=True).exists():
            continue
        a = InterviewAssignment.objects.create(application=application, round=round_obj, interviewer=interviewer,
                                               feedback_due_at=due_at, created_by=user, updated_by=user)
        if competencies:
            a.competencies.set(competencies)
        created.append(a)
        link = reverse("interviews:assigned_detail", args=[a.pk])
        notify(interviewer, "ASSIGNMENT", f"New assignment: {application.candidate.display_name}",
               f"{round_obj.name} for {application.requisition.title}. Feedback due {timezone.localtime(due_at):%d %b %Y %H:%M}.",
               link)
        queue_email("interview_assignment", interviewer.email, {
            "candidate": application.candidate.display_name, "round": round_obj.name,
            "position": application.requisition.title, "due_at": due_at, "name": interviewer.get_short_name(),
            "link": settings.APP_BASE_URL + link}, related=a, dedupe_key=f"assign:{a.pk}")
        log_action(user, "interview.assigned", obj=a, application=application,
                   detail={"interviewer": interviewer.email, "round": round_obj.name, "from": "Unassigned", "to": "Assigned"})
    return created


def _schedule_context(schedule: InterviewSchedule) -> dict:
    app = schedule.application
    return {"position": app.requisition.title, "candidate": app.candidate.display_name, "round": schedule.round.name,
            "date": f"{schedule.interview_date:%d %b %Y}", "start": schedule.start_time.strftime("%H:%M"),
            "end": schedule.end_time.strftime("%H:%M"), "time_zone": schedule.time_zone,
            "mode": schedule.get_mode_display(), "meeting_link": schedule.meeting_link, "location": schedule.location,
            "reason": schedule.cancel_reason}


def _send_schedule_emails(schedule: InterviewSchedule, template: str, key: str) -> None:
    ctx = _schedule_context(schedule)
    if schedule.notify_candidate:
        queue_email(template, schedule.application.candidate.email, {**ctx, "recipient_type": "candidate"},
                    related=schedule, dedupe_key=f"{key}:cand:{schedule.pk}:{schedule.reschedule_count}")
    if schedule.notify_interviewers:
        for a in schedule.assignments.filter(is_active=True).select_related("interviewer"):
            notify(a.interviewer, "ASSIGNMENT", f"{template.replace('_', ' ').title()} · {schedule.round}",
                   str(schedule), reverse("interviews:assigned_detail", args=[a.pk]))
            queue_email(template, a.interviewer.email, {**ctx, "recipient_type": "interviewer",
                                                        "link": settings.APP_BASE_URL + reverse(
                                                            "interviews:assigned_detail", args=[a.pk])},
                        related=schedule, dedupe_key=f"{key}:int:{schedule.pk}:{a.pk}:{schedule.reschedule_count}")


@transaction.atomic
def schedule_interview(application, *, round_obj, data: dict, user=None) -> InterviewSchedule:
    require(has_role(user, "HR", "ADMIN"))
    stage = flow.lock_stage(application.pk, round_obj.pk, flow.SCHEDULABLE)
    round_obj = stage.round
    assignments = flow.panel(stage)
    if assignments.filter(schedule__status="COMPLETED").exists():
        raise ValidationError("A completed interview requires an authorized reassessment before scheduling again.")
    if assignments.count() < round_obj.required_interviewers:
        raise ValidationError(f"Assign at least {round_obj.required_interviewers} interviewer(s) before scheduling.")
    _validate_schedule(data)
    existing = InterviewSchedule.objects.filter(application=application, round=round_obj,
                                                status=InterviewSchedule.Status.SCHEDULED).first()
    if existing:
        return reschedule(existing, data, user)
    schedule = InterviewSchedule.objects.create(application=application, round=round_obj, created_by=user,
                                                updated_by=user, **data)
    _link_panel(stage, schedule)
    _send_schedule_emails(schedule, "interview_schedule_confirmation", "sched")
    log_action(user, "interview.scheduled", obj=schedule, application=application,
               detail={"from": stage.status, "to": "SCHEDULED", "date": str(schedule.interview_date), "start": str(schedule.start_time)})
    flow.sync(stage, user)
    return schedule


@transaction.atomic
def reschedule(schedule: InterviewSchedule, data: dict, user=None) -> InterviewSchedule:
    stage, schedule = _editable(schedule, user)
    _validate_schedule(data)
    if all(getattr(schedule, k) == v for k, v in data.items()):
        return schedule
    previous = schedule.start_at.isoformat()
    for k, v in data.items():
        setattr(schedule, k, v)
    schedule.status = InterviewSchedule.Status.SCHEDULED
    schedule.reschedule_count += 1
    schedule.updated_by = user
    schedule.save()
    _link_panel(stage, schedule)
    _send_schedule_emails(schedule, "interview_rescheduled", "resched")
    log_action(user, "interview.rescheduled", obj=schedule, application=schedule.application,
               detail={"from": previous, "to": schedule.start_at.isoformat(), "round": str(schedule.round)})
    flow.sync(stage, user)
    return schedule


@transaction.atomic
def cancel(schedule: InterviewSchedule, reason: str, user=None) -> None:
    stage, schedule = _editable(schedule, user)
    if not reason.strip() or schedule.status != InterviewSchedule.Status.SCHEDULED:
        raise ValidationError("Only scheduled interviews can be cancelled.")
    schedule.status = InterviewSchedule.Status.CANCELLED
    schedule.cancel_reason = reason
    schedule.updated_by = user
    schedule.save()
    _send_schedule_emails(schedule, "interview_cancelled", "cancel")
    log_action(user, "interview.cancelled", obj=schedule, application=schedule.application, detail={"from": "SCHEDULED", "to": "CANCELLED", "reason": reason})
    flow.sync(stage, user)


@transaction.atomic
def mark_completed(schedule: InterviewSchedule, user=None) -> None:
    stage, schedule = _editable(schedule, user)
    if not schedule.has_started:
        raise ValidationError(
            f"{schedule.round} starts on {schedule.start_at:%d %b %Y at %H:%M} {schedule.time_zone}. "
            "Mark it completed after the interview takes place."
        )
    schedule.status = InterviewSchedule.Status.COMPLETED
    schedule.updated_by = user
    schedule.save(update_fields=["status", "updated_by", "updated_at"])
    log_action(user, "interview.completed", obj=schedule, application=schedule.application,
               detail={"from": "SCHEDULED", "to": "COMPLETED"})
    flow.sync(stage, user)


@transaction.atomic
def send_feedback_reminder(assignment: InterviewAssignment, user=None, manual: bool = True) -> bool:
    require(has_role(user, "HR", "ADMIN"))
    try:
        stage = flow.lock_stage(assignment.application_id, assignment.round_id, flow.EVALUABLE + (flow.R.ASSIGNED,))
    except ValidationError:
        return False
    assignment = flow.panel(stage).filter(pk=assignment.pk).first()
    if (not assignment or (assignment.schedule_id and assignment.schedule.status == "CANCELLED")
            or (stage.status == flow.R.REASSESSMENT and not assignment.schedule_id)):
        return False
    from apps.notifications.models import EmailQueue
    prefix = f"fb-reminder:{assignment.pk}:"
    if EmailQueue.objects.filter(dedupe_key__startswith=prefix,
                                 created_at__gte=timezone.now() - timedelta(minutes=5)).exists():
        return False
    fb = assignment.feedback_obj
    if fb is not None and fb.status == "SUBMITTED":
        return False
    assignment.reminder_count += 1
    assignment.save(update_fields=["reminder_count", "updated_at"])
    app = assignment.application
    link = reverse("evaluations:evaluate", args=[assignment.pk])
    notify(assignment.interviewer, "REMINDER", f"Feedback pending: {app.candidate.display_name}",
           f"{assignment.round.name} feedback was due {timezone.localtime(assignment.feedback_due_at):%d %b %Y %H:%M}.", link)
    key = f"fb-reminder:{assignment.pk}:{'m' if manual else 'a'}:{assignment.reminder_count}"
    queue_email("feedback_reminder", assignment.interviewer.email, {
        "candidate": app.candidate.display_name, "round": assignment.round.name, "due_at": assignment.feedback_due_at,
        "name": assignment.interviewer.get_short_name(), "link": settings.APP_BASE_URL + link}, related=assignment, dedupe_key=key)
    log_action(user, "feedback.reminder_sent", obj=assignment, application=app, detail={"manual": manual})
    return True


@transaction.atomic
def reassign(assignment: InterviewAssignment, new_interviewer, user=None, reason: str = "") -> InterviewAssignment:
    require(has_role(user, "HR", "ADMIN"))
    stage = flow.lock_stage(assignment.application_id, assignment.round_id,
                            flow.EVALUABLE + (flow.R.ASSIGNED, flow.R.CANCELLED))
    assignment = flow.panel(stage).filter(pk=assignment.pk).first()
    if not assignment or not reason.strip():
        raise ValidationError("Select an active assignment and provide a replacement reason.")
    fb = assignment.feedback_obj
    if fb is not None and (fb.status == "SUBMITTED" or fb.version > 1):
        raise ValidationError("Interviews with submitted feedback cannot be reassigned.")
    if new_interviewer.pk == assignment.interviewer_id:
        raise ValidationError("Select a different interviewer.")
    assignment.is_active = False
    assignment.deactivated_reason = reason or "Reassigned"
    assignment.updated_by = user
    assignment.save()
    created = _assign(stage, [new_interviewer], max(assignment.feedback_due_at, timezone.now() + timedelta(days=1)),
                      list(assignment.competencies.all()), user)
    if created:
        new = created[0]
        new.reassigned_from = assignment
        new.schedule = assignment.schedule
        new.save(update_fields=["reassigned_from", "schedule"])
        log_action(user, "interview.reassigned", obj=new, application=assignment.application,
                   detail={"from": assignment.interviewer.email, "to": new_interviewer.email, "reason": reason})
        flow.sync(stage, user)
        return new
    raise ValidationError("The selected interviewer is already assigned to this round.")


def _editable(schedule, user):
    require(has_role(user, "HR", "ADMIN"))
    stage = flow.lock_stage(schedule.application_id, schedule.round_id, flow.SCHEDULABLE + (flow.R.IN_PROGRESS,))
    schedule = InterviewSchedule.objects.get(pk=schedule.pk)
    if (schedule.status != "SCHEDULED" or schedule.application_id != stage.application_id
            or schedule.round_id != stage.round_id or not flow.panel(stage).filter(schedule=schedule).exists()):
        raise ValidationError("Only the current scheduled interview can be changed.")
    return stage, schedule


def _validate_schedule(data):
    from zoneinfo import ZoneInfoNotFoundError
    allowed = {"interview_date", "start_time", "end_time", "time_zone", "mode", "meeting_link", "location",
               "notify_candidate", "notify_interviewers"}
    if set(data) - allowed:
        raise ValidationError("Invalid schedule fields.")
    sched = InterviewSchedule(**data)
    sched.full_clean(exclude=["application", "round"], validate_unique=False)
    try:
        if sched.start_at <= timezone.now() or sched.end_at.timestamp() <= sched.start_at.timestamp():
            raise ValidationError("Choose a future interview with a positive duration.")
    except (ZoneInfoNotFoundError, ValueError):
        raise ValidationError("Choose a valid time zone.")
    if sched.mode == "VIDEO" and not sched.meeting_link:
        raise ValidationError("Video interviews require a link.")
    if sched.mode == "IN_PERSON" and not sched.location.strip():
        raise ValidationError("In-person interviews require a location.")


def _link_panel(stage, schedule):
    updates = {"schedule": schedule}
    if stage.round.feedback_hours:
        try:
            updates["feedback_due_at"] = schedule.end_at + timedelta(hours=stage.round.feedback_hours)
        except OverflowError as exc:
            raise ValidationError("Choose a deadline that falls within the calendar.") from exc
    elif stage.status == flow.R.REASSESSMENT:
        updates["feedback_due_at"] = schedule.end_at + timedelta(days=1)
    flow.panel(stage).update(**updates)
