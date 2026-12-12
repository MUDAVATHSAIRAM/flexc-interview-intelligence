"""Controlled candidate lifecycle transitions.

Change ALLOWED_TRANSITIONS to adjust the workflow. Every change is recorded in the
audit/activity history.
"""
from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from apps.audit.services import log_action

from .models import CandidateApplication

S = CandidateApplication.Status

_LATE = [S.ON_HOLD, S.WITHDRAWN, S.CLOSED]
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    S.INVITED: {S.REGISTRATION_PENDING, S.REGISTERED, S.INVITATION_EXPIRED, S.INVITATION_REVOKED, S.WITHDRAWN, S.CLOSED},
    S.REGISTRATION_PENDING: {S.REGISTERED, S.INVITATION_EXPIRED, S.INVITATION_REVOKED, S.INVITED, S.WITHDRAWN, S.CLOSED},
    S.INVITATION_EXPIRED: {S.INVITED, S.CLOSED},
    S.INVITATION_REVOKED: {S.INVITED, S.CLOSED},
    S.REGISTERED: {S.INTERVIEW_ASSIGNED, *_LATE},
    S.INTERVIEW_ASSIGNED: {S.REGISTERED, S.INTERVIEW_SCHEDULED, S.EVALUATION_IN_PROGRESS, S.ASSESSMENT_COMPLETED,
                           S.INTERVIEW_CANCELLED, *_LATE},
    S.INTERVIEW_SCHEDULED: {S.INTERVIEW_ASSIGNED, S.EVALUATION_IN_PROGRESS, S.ASSESSMENT_COMPLETED,
                            S.INTERVIEW_CANCELLED, *_LATE},
    S.INTERVIEW_CANCELLED: {S.INTERVIEW_ASSIGNED, S.INTERVIEW_SCHEDULED, S.EVALUATION_IN_PROGRESS, S.REGISTERED, *_LATE},
    S.EVALUATION_IN_PROGRESS: {S.REGISTERED, S.INTERVIEW_ASSIGNED, S.INTERVIEW_SCHEDULED, S.ASSESSMENT_COMPLETED,
                               S.INTERVIEW_CANCELLED, *_LATE},
    S.ASSESSMENT_COMPLETED: {S.AWAITING_APPROVAL, S.EVALUATION_IN_PROGRESS, S.INTERVIEW_ASSIGNED,
                             S.INTERVIEW_SCHEDULED, *_LATE},
    S.AWAITING_APPROVAL: {S.APPROVED, S.ASSESSMENT_COMPLETED, S.EVALUATION_IN_PROGRESS, S.INTERVIEW_ASSIGNED,
                          S.INTERVIEW_SCHEDULED, *_LATE},
    S.APPROVED: {S.REPORT_GENERATED, S.AWAITING_APPROVAL, S.EVALUATION_IN_PROGRESS, S.CLOSED},
    S.REPORT_GENERATED: {S.REPORT_DELIVERED, S.AWAITING_APPROVAL, S.EVALUATION_IN_PROGRESS, S.CLOSED},
    S.REPORT_DELIVERED: {S.REPORT_GENERATED, S.AWAITING_APPROVAL, S.EVALUATION_IN_PROGRESS, S.CLOSED},
    S.ON_HOLD: {S.REGISTERED, S.INTERVIEW_ASSIGNED, S.INTERVIEW_SCHEDULED, S.EVALUATION_IN_PROGRESS,
                S.ASSESSMENT_COMPLETED, S.AWAITING_APPROVAL, S.WITHDRAWN, S.CLOSED},
    S.WITHDRAWN: {S.CLOSED},
    S.CLOSED: set(),
}

# Statuses HR may set manually from the candidate profile.
MANUAL_STATUSES = {S.ON_HOLD, S.WITHDRAWN, S.CLOSED}
PASSIVE_STATUSES = {S.INVITED, S.REGISTRATION_PENDING, S.INVITATION_EXPIRED, S.INVITATION_REVOKED,
                    S.ON_HOLD, S.WITHDRAWN, S.CLOSED, S.APPROVED, S.REPORT_GENERATED, S.REPORT_DELIVERED,
                    S.AWAITING_APPROVAL}


class InvalidTransition(Exception):
    pass


def can_transition(application: CandidateApplication, to_status: str) -> bool:
    return to_status == application.status or to_status in ALLOWED_TRANSITIONS.get(application.status, set())


@transaction.atomic
def transition(application: CandidateApplication, to_status: str, user=None, note: str = "") -> CandidateApplication:
    app = CandidateApplication.objects.select_for_update().get(pk=application.pk)
    if app.report_eligible and to_status in (S.ON_HOLD, S.WITHDRAWN, S.EVALUATION_IN_PROGRESS, S.REGISTERED):
        raise InvalidTransition("The interview process is already finished.")
    if app.status == to_status:
        application.status = app.status
        return app
    if to_status not in ALLOWED_TRANSITIONS.get(app.status, set()):
        raise InvalidTransition(f"Cannot move from {app.get_status_display()} to {S(to_status).label}.")
    old = app.status
    if to_status == S.ON_HOLD:
        app.status_before_hold = old
    if to_status in (S.CLOSED, S.WITHDRAWN) and app.interview_status == "ACTIVE":
        app.interview_status = "STOPPED"
        app.save(update_fields=["interview_status"])
        app.stages.filter(finished_at__isnull=True).update(status="CANCELLED", finished_at=timezone.now())
        app.schedules.filter(status="SCHEDULED").update(status="CANCELLED", cancel_reason=note or to_status)
    app.status = to_status
    app.status_changed_at = timezone.now()
    if user is not None and getattr(user, "is_authenticated", False):
        app.updated_by = user
    app.save(update_fields=["status", "status_before_hold", "status_changed_at", "updated_by", "updated_at"])
    log_action(user, "candidate.status_changed", obj=app,
               detail={"from": S(old).label, "to": S(to_status).label, "note": note})
    application.status = app.status
    application.status_before_hold = app.status_before_hold
    return app


def safe_transition(application, to_status, user=None, note="") -> bool:
    try:
        transition(application, to_status, user, note)
        return True
    except InvalidTransition:
        return False
