"""Scheduled reminder generation (run by `generate_reminders` / `run_automation`)."""
from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from apps.interviews.progression import actionable
from apps.audit.services import log_action

from .models import EmailQueue, ReminderRule
from .services import notify, queue_email


def registration_reminders(now=None) -> int:
    """Remind candidates whose invitation expires soon. The link is rotated (old link stops working)."""
    from apps.core.tokens import generate_token
    from apps.invitations.models import CandidateInvitation, InvitationStatus
    from apps.invitations.services import candidate_link

    rule = ReminderRule.get("REGISTRATION_PENDING")
    if not rule.is_active:
        return 0
    now = now or timezone.now()
    window_end = now + timedelta(hours=rule.offset_hours)
    count = 0
    for inv in CandidateInvitation.objects.filter(status__in=[InvitationStatus.PENDING, InvitationStatus.SENT],
                                                  expires_at__gt=now, expires_at__lte=window_end,
                                                  reminder_count__lt=rule.max_occurrences).select_related("requisition"):
        raw, digest = generate_token()
        inv.token_hash = digest
        inv.reminder_count += 1
        inv.save(update_fields=["token_hash", "reminder_count", "updated_at"])
        queue_email("candidate_reminder", inv.email, {"position": inv.requisition.title, "link": candidate_link(raw),
                                                      "expires_at": inv.expires_at}, contains_secret=True,
                    related=inv, dedupe_key=f"cand-reminder:{inv.pk}:{inv.reminder_count}")
        log_action(None, "invitation.candidate_reminder", obj=inv, application=inv.application)
        count += 1
    return count


def interview_reminders(now=None) -> int:
    from apps.interviews.models import InterviewSchedule

    rule = ReminderRule.get("INTERVIEW_UPCOMING")
    if not rule.is_active:
        return 0
    now = now or timezone.now()
    count = 0
    horizon = (now + timedelta(hours=rule.offset_hours)).date() + timedelta(days=1)
    for s in actionable(InterviewSchedule.objects.all()).filter(status="SCHEDULED", interview_date__gte=now.date() - timedelta(days=1),
                                              interview_date__lte=horizon).select_related(
            "application__candidate", "application__requisition", "round"):
        if not (now < s.start_at <= now + timedelta(hours=rule.offset_hours)):
            continue
        ctx = {"position": s.application.requisition.title, "candidate": s.application.candidate.display_name,
               "round": s.round.name, "date": f"{s.interview_date:%d %b %Y}", "start": s.start_time.strftime("%H:%M"),
               "time_zone": s.time_zone, "mode": s.get_mode_display(), "meeting_link": s.meeting_link,
               "location": s.location}
        if s.notify_candidate and queue_email("interview_reminder", s.application.candidate.email,
                                              {**ctx, "recipient_type": "candidate"},
                                              related=s, dedupe_key=f"int-reminder:cand:{s.pk}:{s.reschedule_count}"):
            count += 1
        if not s.notify_interviewers:
            continue
        for a in s.assignments.filter(is_active=True, interviewer__is_active=True).select_related("interviewer"):
            if queue_email("interview_reminder", a.interviewer.email, {**ctx, "recipient_type": "interviewer"},
                           related=s, dedupe_key=f"int-reminder:int:{s.pk}:{a.pk}:{s.reschedule_count}"):
                count += 1
    return count


def feedback_reminders(now=None) -> int:
    from apps.interviews.models import InterviewAssignment

    rule = ReminderRule.get("FEEDBACK_OVERDUE")
    if not rule.is_active:
        return 0
    now = now or timezone.now()
    count = 0
    threshold = now - timedelta(hours=rule.offset_hours)
    for a in (actionable(InterviewAssignment.objects.all()).exclude(schedule__status="CANCELLED").filter(is_active=True, feedback_due_at__lt=threshold, interviewer__is_active=True)
              .exclude(feedback__status="SUBMITTED").select_related("application__candidate", "round", "interviewer")):
        if a.feedback_obj and a.feedback.version > 1 and not a.schedule_id:
            continue
        elapsed = (threshold - a.feedback_due_at).total_seconds() / 3600
        n = 1 + (int(elapsed // rule.repeat_every_hours) if rule.repeat_every_hours else 0)
        n = min(n, rule.max_occurrences)
        key = f"fb-auto:{a.pk}:{getattr(a.feedback_obj, 'version', 1)}:{n}"
        if EmailQueue.objects.filter(dedupe_key=key).exists():
            continue
        link = reverse("evaluations:evaluate", args=[a.pk])
        if queue_email("feedback_reminder", a.interviewer.email, {
                "candidate": a.application.candidate.display_name, "round": a.round.name, "due_at": a.feedback_due_at,
                "name": a.interviewer.get_short_name(), "link": settings.APP_BASE_URL + link}, related=a, dedupe_key=key):
            a.reminder_count += 1
            a.save(update_fields=["reminder_count", "updated_at"])
            notify(a.interviewer, "REMINDER", f"Feedback overdue: {a.application.candidate.display_name}",
                   f"{a.round.name} feedback is overdue.", link)
            count += 1
    return count


def generate_all(now=None) -> dict:
    return {"registration": registration_reminders(now), "interview": interview_reminders(now),
            "feedback": feedback_reminders(now)}
