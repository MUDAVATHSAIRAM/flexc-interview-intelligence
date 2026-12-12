"""Notification and email-queue services.

queue_email() renders a template into the EmailQueue table. process_queue() sends due
jobs with retries, logs each attempt and recovers abandoned 'processing' jobs.
"""
from __future__ import annotations

from contextvars import ContextVar
import logging
import re
from datetime import timedelta

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import IntegrityError, transaction
from django.template.loader import render_to_string
from django.utils import timezone

from .email_templates import EMAIL_SUBJECTS
from .models import EmailDeliveryLog, EmailQueue, Notification

logger = logging.getLogger(__name__)
STALE_LOCK_MINUTES = 15
seeding = ContextVar("seeding", default=False)
REDACTED = "[Content removed after processing because it contained a one-time secure link.]"


class _SafeDict(dict):
    def __missing__(self, key):
        return ""


def notify(recipients, category: str, title: str, message: str = "", link: str = "") -> int:
    users = [recipients] if hasattr(recipients, "pk") else list(recipients)
    objs = [Notification(recipient=u, category=category, title=title[:200], message=message, link_url=link[:300])
            for u in users if u is not None and u.is_active]
    Notification.objects.bulk_create(objs)
    return len(objs)


def hr_users():
    from apps.accounts.models import User
    return User.objects.filter(role__in=["HR", "ADMIN"], is_active=True)


def approver_users(application=None):
    from django.db.models import Q

    from apps.accounts.models import User
    cond = Q(role="ADMIN") | Q(role="HR", can_approve_assessments=True)
    if application is not None and application.panel_lead_id:
        cond |= Q(pk=application.panel_lead_id, can_approve_assessments=True)
    return User.objects.filter(cond, is_active=True).distinct()


def scrub_error(text: str) -> str:
    """Remove credentials, tokens and emails from error text before storing it."""
    text = re.sub(r"(password|passwd|pwd|token|secret)\S*", "[redacted]", str(text), flags=re.I)
    text = re.sub(r"[A-Za-z0-9_\-]{32,}", "[redacted]", text)
    return text[:1000]


def queue_email(template_key: str, to_email: str, context: dict | None = None, *, dedupe_key: str | None = None,
                scheduled_at=None, attachments: list | None = None, contains_secret: bool = False,
                related=None, send_now: bool | None = None) -> EmailQueue | None:
    """Render and enqueue an email. Returns None when the dedupe key already exists."""
    from apps.core.models import ApplicationSettings

    if seeding.get():
        return None
    ctx = {"base_url": settings.APP_BASE_URL, "app_name": "FlexC Interview Intelligence"}
    ctx.update(context or {})
    subject_tpl = ctx.pop("subject", None) or EMAIL_SUBJECTS.get(template_key, "FlexC Interview Intelligence")
    subject = subject_tpl.format_map(_SafeDict({k: str(v) for k, v in ctx.items()}))[:255]
    body_text = render_to_string(f"emails/{template_key}.txt", ctx)
    body_html = render_to_string(f"emails/{template_key}.html", ctx)
    try:
        with transaction.atomic():
            job = EmailQueue.objects.create(
                template_key=template_key, to_email=to_email, subject=subject, body_text=body_text,
                body_html=body_html, attachments=attachments or [], dedupe_key=dedupe_key,
                contains_secret=contains_secret, scheduled_at=scheduled_at or timezone.now(),
                max_retries=ApplicationSettings.load().max_email_retries,
                related_type=related.__class__.__name__ if related is not None else "",
                related_id=str(related.pk) if related is not None else "",
            )
    except IntegrityError:
        logger.info("Duplicate email suppressed: %s", dedupe_key)
        return None
    if send_now is None:
        send_now = getattr(settings, "EMAIL_QUEUE_SEND_IMMEDIATELY", True)
    if send_now and job.scheduled_at <= timezone.now():
        transaction.on_commit(lambda: process_job_id(job.pk))
    return job


def _lock_job(job_id: int) -> EmailQueue | None:
    with transaction.atomic():
        job = (EmailQueue.objects.select_for_update(skip_locked=True)
               .filter(pk=job_id, status=EmailQueue.Status.PENDING, scheduled_at__lte=timezone.now()).first())
        if job is None:
            return None
        job.status = EmailQueue.Status.PROCESSING
        job.locked_at = timezone.now()
        job.save(update_fields=["status", "locked_at", "updated_at"])
        return job


def _build_message(job: EmailQueue) -> EmailMultiAlternatives:
    from apps.core.storage import private_storage

    msg = EmailMultiAlternatives(job.subject, job.body_text, settings.DEFAULT_FROM_EMAIL, [job.to_email])
    if job.body_html:
        msg.attach_alternative(job.body_html, "text/html")
    for att in job.attachments or []:
        with private_storage.open(att["path"], "rb") as fh:
            msg.attach(att.get("filename", "attachment.pdf"), fh.read(), att.get("mimetype", "application/pdf"))
    return msg


def _after_final(job: EmailQueue, success: bool) -> None:
    """Hooks run when a job reaches SENT or a final FAILED state."""
    if job.contains_secret:
        EmailQueue.objects.filter(pk=job.pk).update(body_text=REDACTED, body_html="")
    if job.related_type in ("CandidateInvitation", "InterviewerInvitation"):
        from apps.invitations.services import mark_delivery
        mark_delivery(job.related_type, job.related_id, success)
    if job.related_type == "ReportDelivery":
        from apps.reports.services import mark_delivery
        mark_delivery(job.related_id, success)
    if not success:
        notify(hr_users(), "EMAIL_FAILURE", f"Email delivery failed: {job.subject[:120]}",
               f"Recipient {job.to_email}. {job.last_error[:200]}", "/notifications/email/")


def process_job_id(job_id: int) -> bool:
    job = _lock_job(job_id)
    if job is None:
        return False
    return _send(job)


def _send(job: EmailQueue) -> bool:
    if job.related_type == "InterviewSchedule":
        from apps.interviews.models import InterviewSchedule
        from apps.interviews.progression import actionable
        schedule = InterviewSchedule.objects.filter(pk=job.related_id).first()
        cancellation = job.template_key == "interview_cancelled"
        if (not schedule or not job.dedupe_key.endswith(f":{schedule.reschedule_count}")
                or (cancellation and schedule.status != "CANCELLED")
                or (not cancellation and (schedule.status != "SCHEDULED" or not actionable(
                    InterviewSchedule.objects.filter(pk=schedule.pk)).exists()))
                or (job.to_email != schedule.application.candidate.email and not schedule.assignments.filter(
                    is_active=True, interviewer__email=job.to_email, interviewer__is_active=True).exists())):
            job.status = "CANCELLED"
            job.last_error = "Schedule or participants changed."
            job.save()
            return False
    if job.related_type == "InterviewAssignment":
        from apps.interviews.models import InterviewAssignment
        from apps.interviews.progression import actionable
        tasks = actionable(InterviewAssignment.objects.filter(pk=job.related_id, is_active=True,
                           interviewer__is_active=True, interviewer__email=job.to_email))
        if not tasks.exclude(feedback__status="SUBMITTED").exclude(schedule__status="CANCELLED").exists():
            job.status = "CANCELLED"
            job.last_error = "This assignment no longer requires feedback."
            job.save()
            return False
    if job.related_type == "ReportDelivery":
        from apps.reports.models import ReportDelivery
        delivery = ReportDelivery.objects.select_related("report__assessment", "report__application").get(pk=job.related_id)
        if (delivery.report.status != "VALID" or not delivery.report.assessment.is_current
                or delivery.report.assessment.status != "APPROVED" or not delivery.report.application.report_eligible):
            job.status = "CANCELLED"
            job.last_error = "Report approval is no longer current."
            job.save()
            delivery.status = "FAILED"
            delivery.save()
            return False
    if job.to_email.lower().endswith(".example") and settings.EMAIL_BACKEND not in (
            "django.core.mail.backends.console.EmailBackend", "django.core.mail.backends.locmem.EmailBackend",
            "django.core.mail.backends.dummy.EmailBackend"):
        job.status = "CANCELLED"
        job.last_error = "Fictional recipient suppressed."
        job.save()
        return False
    attempt = job.retry_count + 1
    try:
        _build_message(job).send(fail_silently=False)
    except Exception as exc:  # noqa: BLE001 - any transport error is retried
        error = scrub_error(f"{exc.__class__.__name__}: {exc}")
        job.retry_count = attempt
        job.last_error = error
        job.locked_at = None
        final = attempt > job.max_retries
        job.status = EmailQueue.Status.FAILED if final else EmailQueue.Status.PENDING
        job.scheduled_at = timezone.now() + timedelta(minutes=5 * (2 ** (attempt - 1)))
        job.save(update_fields=["retry_count", "last_error", "locked_at", "status", "scheduled_at", "updated_at"])
        EmailDeliveryLog.objects.create(job=job, attempt=attempt, status="FAILED", message=error)
        logger.warning("Email job %s failed (attempt %s)", job.pk, attempt)
        if final:
            _after_final(job, False)
        return False
    job.status = EmailQueue.Status.SENT
    job.sent_at = timezone.now()
    job.locked_at = None
    job.last_error = ""
    job.save(update_fields=["status", "sent_at", "locked_at", "last_error", "updated_at"])
    EmailDeliveryLog.objects.create(job=job, attempt=attempt, status="SENT", message="Delivered to email backend")
    _after_final(job, True)
    return True


def recover_stale_jobs() -> int:
    cutoff = timezone.now() - timedelta(minutes=STALE_LOCK_MINUTES)
    return EmailQueue.objects.filter(status=EmailQueue.Status.PROCESSING, locked_at__lt=cutoff).update(
        status=EmailQueue.Status.PENDING, locked_at=None)


def process_queue(limit: int = 100) -> dict:
    recovered = recover_stale_jobs()
    sent = failed = 0
    ids = list(EmailQueue.objects.filter(status=EmailQueue.Status.PENDING, scheduled_at__lte=timezone.now())
               .order_by("scheduled_at").values_list("pk", flat=True)[:limit])
    for job_id in ids:
        job = _lock_job(job_id)
        if job is None:
            continue
        if _send(job):
            sent += 1
        else:
            failed += 1
    return {"recovered": recovered, "sent": sent, "failed": failed}


def retry_job(job: EmailQueue) -> None:
    job.status = EmailQueue.Status.PENDING
    job.scheduled_at = timezone.now()
    job.max_retries = max(job.max_retries, job.retry_count + 1)
    job.save(update_fields=["status", "scheduled_at", "max_retries", "updated_at"])
