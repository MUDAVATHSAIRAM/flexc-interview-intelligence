"""Invitation engine: create, resend, revoke, validate and consume invitations.

Raw tokens only ever exist in memory and inside the outgoing email; the database stores
SHA-256 hashes. Tokens are consumed only on successful form submission – never on GET –
so email security scanners that open links do not burn them.
"""
from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.audit.services import log_action
from apps.core.models import ApplicationSettings
from apps.core.tokens import generate_token, hash_token
from apps.notifications.services import queue_email

from .models import CandidateInvitation, InterviewerInvitation, InvitationStatus


class InvitationError(Exception):
    pass


def candidate_link(raw: str) -> str:
    return settings.APP_BASE_URL + reverse("invitations:register", args=[raw])


def interviewer_link(raw: str) -> str:
    return settings.APP_BASE_URL + reverse("accounts:activate", args=[raw])


# ----------------------------------------------------------------- candidates
@transaction.atomic
def create_candidate_invitation(*, requisition, email: str, hours: int | None, message: str = "", user=None,
                                application=None) -> tuple[CandidateInvitation, str]:
    from apps.candidates.models import Candidate, CandidateApplication

    email = email.strip().lower()
    if not requisition.is_open:
        raise InvitationError("Invitations can only be sent for open requisitions.")
    hours = hours or ApplicationSettings.load().candidate_invitation_hours
    if application is None:
        candidate, _ = Candidate.objects.get_or_create(email=email, defaults={"created_by": user})
        application, created = CandidateApplication.objects.get_or_create(
            candidate=candidate, requisition=requisition,
            defaults={"status": CandidateApplication.Status.INVITED, "registration_method": "INVITATION",
                      "created_by": user})
        if not created:
            if application.is_registered:
                raise InvitationError("This candidate is already registered for this requisition.")
    # Invalidate any open invitation for the same application.
    for old in CandidateInvitation.objects.select_for_update().filter(application=application,
                                                                       status__in=BaseOpen()):
        old.status = InvitationStatus.REVOKED
        old.revoked_at = timezone.now()
        old.save(update_fields=["status", "revoked_at", "updated_at"])
    raw, digest = generate_token()
    inv = CandidateInvitation.objects.create(
        email=email, requisition=requisition, application=application, token_hash=digest, message=message,
        expires_at=timezone.now() + timedelta(hours=hours), invited_by=user)
    from apps.candidates.workflow import safe_transition
    safe_transition(application, "INVITED", user, "Invitation sent")
    queue_email("candidate_invitation", email, {
        "position": requisition.title, "customer": requisition.customer.name, "link": candidate_link(raw),
        "expires_at": inv.expires_at, "message": message}, contains_secret=True, related=inv,
        dedupe_key=f"cand-inv:{inv.pk}")
    log_action(user, "invitation.candidate_sent", obj=inv, application=application,
               detail={"email": email, "requisition": requisition.code, "valid_hours": hours})
    return inv, raw


def BaseOpen():
    return [InvitationStatus.PENDING, InvitationStatus.SENT, InvitationStatus.DELIVERY_FAILED]


@transaction.atomic
def resend_candidate_invitation(inv: CandidateInvitation, user=None, hours: int | None = None):
    if inv.status == InvitationStatus.USED:
        raise InvitationError("This invitation was already used.")
    new, raw = create_candidate_invitation(requisition=inv.requisition, email=inv.email, hours=hours,
                                           message=inv.message, user=user, application=inv.application)
    CandidateInvitation.objects.filter(pk=inv.pk).update(replaced_by=new, status=InvitationStatus.REVOKED,
                                                        revoked_at=inv.revoked_at or timezone.now())
    log_action(user, "invitation.candidate_resent", obj=new, application=inv.application)
    return new, raw


@transaction.atomic
def revoke_candidate_invitation(inv: CandidateInvitation, user=None):
    if inv.status not in BaseOpen():
        raise InvitationError("Only open invitations can be revoked.")
    inv.status = InvitationStatus.REVOKED
    inv.revoked_at = timezone.now()
    inv.save(update_fields=["status", "revoked_at", "updated_at"])
    if inv.application_id:
        from apps.candidates.workflow import safe_transition
        safe_transition(inv.application, "INVITATION_REVOKED", user, "Invitation revoked")
    log_action(user, "invitation.candidate_revoked", obj=inv, application=inv.application)


def get_candidate_invitation(raw: str) -> CandidateInvitation | None:
    return (CandidateInvitation.objects.select_related("requisition", "requisition__customer", "application")
            .filter(token_hash=hash_token(raw)).first())


# ----------------------------------------------------------------- interviewers
@transaction.atomic
def create_interviewer_invitation(*, email: str, designation: str = "", expertise: str = "", hours: int | None = None,
                                  user=None, role: str = "INTERVIEWER") -> tuple[InterviewerInvitation, str]:
    from apps.accounts.models import User, get_or_create_profile
    from apps.accounts.services import set_expertise

    email = email.strip().lower()
    hours = hours or ApplicationSettings.load().interviewer_invitation_hours
    invitee = User.objects.filter(email__iexact=email).first()
    if invitee and invitee.has_usable_password():
        raise InvitationError("An active account already exists for this email.")
    if invitee is None:
        invitee = User.objects.create_user(email=email, password=None, role=role, is_active=False)
    profile = get_or_create_profile(invitee)
    if designation:
        profile.designation = designation
        profile.save()
    if expertise:
        set_expertise(invitee, expertise)
    for old in InterviewerInvitation.objects.select_for_update().filter(user=invitee, status__in=BaseOpen()):
        old.status = InvitationStatus.REVOKED
        old.revoked_at = timezone.now()
        old.save(update_fields=["status", "revoked_at", "updated_at"])
    raw, digest = generate_token()
    inv = InterviewerInvitation.objects.create(email=email, user=invitee, token_hash=digest, invited_by=user,
                                               expires_at=timezone.now() + timedelta(hours=hours))
    queue_email("interviewer_invitation", email, {
        "link": interviewer_link(raw), "expires_at": inv.expires_at,
        "invited_by": user.get_full_name() if user else "FlexC HR"}, contains_secret=True, related=inv,
        dedupe_key=f"int-inv:{inv.pk}")
    log_action(user, "invitation.interviewer_sent", obj=inv, detail={"email": email, "valid_hours": hours})
    return inv, raw


@transaction.atomic
def resend_interviewer_invitation(inv: InterviewerInvitation, user=None):
    if inv.status == InvitationStatus.USED or inv.user.has_usable_password():
        raise InvitationError("This interviewer has already activated the account.")
    new, raw = create_interviewer_invitation(email=inv.email, user=user, role=inv.user.role)
    InterviewerInvitation.objects.filter(pk=inv.pk).update(replaced_by=new)
    return new, raw


def get_interviewer_invitation(raw: str) -> InterviewerInvitation | None:
    return InterviewerInvitation.objects.select_related("user").filter(token_hash=hash_token(raw)).first()


@transaction.atomic
def activate_interviewer(raw: str, data: dict):
    from apps.accounts.services import update_profile

    inv = InterviewerInvitation.objects.select_for_update().filter(token_hash=hash_token(raw)).first()
    if inv is None or not inv.is_usable:
        raise InvitationError("This activation link is invalid, expired or already used.")
    user = inv.user
    update_profile(user, first_name=data["first_name"], last_name=data.get("last_name", ""),
                   designation=data["designation"], expertise=data["expertise"])
    user.set_password(data["password1"])
    user.is_active = True
    user.save()
    inv.status = InvitationStatus.USED
    inv.used_at = timezone.now()
    inv.save(update_fields=["status", "used_at", "updated_at"])
    queue_email("interviewer_activated", user.email, {"name": user.get_short_name(),
                                                      "login_url": settings.APP_BASE_URL + reverse("accounts:login")},
                dedupe_key=f"int-activated:{inv.pk}")
    from apps.notifications.services import hr_users, notify
    notify(hr_users(), "INVITATION", f"Interviewer activated: {user}", f"{user.email} activated their account.",
           reverse("interviewers:detail", args=[user.pk]))
    log_action(user, "invitation.interviewer_activated", obj=user)
    return user


# ----------------------------------------------------------------- delivery & expiry
def mark_delivery(related_type: str, related_id: str, success: bool) -> None:
    model = CandidateInvitation if related_type == "CandidateInvitation" else InterviewerInvitation
    qs = model.objects.filter(pk=related_id, status__in=[InvitationStatus.PENDING, InvitationStatus.SENT,
                                                         InvitationStatus.DELIVERY_FAILED])
    if success:
        qs.update(status=InvitationStatus.SENT, sent_at=timezone.now())
    else:
        qs.update(status=InvitationStatus.DELIVERY_FAILED)


def expire_invitations() -> int:
    """Mark overdue invitations as expired and notify candidates (if the rule is active)."""
    from apps.candidates.workflow import safe_transition
    from apps.notifications.models import ReminderRule

    now = timezone.now()
    count = 0
    notify_rule = ReminderRule.get("INVITATION_EXPIRY")
    for inv in CandidateInvitation.objects.filter(status__in=BaseOpen(), expires_at__lte=now).select_related(
            "application", "requisition"):
        inv.status = InvitationStatus.EXPIRED
        inv.save(update_fields=["status", "updated_at"])
        if inv.application_id:
            safe_transition(inv.application, "INVITATION_EXPIRED", None, "Invitation expired")
        if notify_rule.is_active:
            queue_email("candidate_invitation_expired", inv.email, {"position": inv.requisition.title},
                        dedupe_key=f"cand-inv-expired:{inv.pk}")
        log_action(None, "invitation.candidate_expired", obj=inv, application=inv.application)
        count += 1
    count += InterviewerInvitation.objects.filter(status__in=BaseOpen(), expires_at__lte=now).update(
        status=InvitationStatus.EXPIRED)
    return count


def cleanup_tokens(days: int = 30) -> int:
    """Replace hashes of long-dead invitations with an unusable marker (they can never validate)."""
    cutoff = timezone.now() - timedelta(days=days)
    total = 0
    for model in (CandidateInvitation, InterviewerInvitation):
        for inv in model.objects.filter(updated_at__lt=cutoff).exclude(status__in=BaseOpen()).exclude(
                token_hash__startswith="x"):
            inv.token_hash = ("x" + hash_token(f"dead:{model.__name__}:{inv.pk}"))[:64]
            inv.save(update_fields=["token_hash"])
            total += 1
    return total
