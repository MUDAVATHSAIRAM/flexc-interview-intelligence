"""PDF generation (WeasyPrint) and resume merging (pypdf), plus authorised delivery."""
from __future__ import annotations

import hashlib
import io
import logging
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Max
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from apps.interviews.progression import eligible
from apps.core.permissions import require, can_review_application, has_role
from apps.audit.services import log_action
from apps.candidates import workflow
from apps.core.models import ApplicationSettings
from apps.core.tokens import generate_token

from .models import GeneratedReport, ReportAccessToken, ReportDelivery

logger = logging.getLogger(__name__)


class ReportError(Exception):
    pass


def static_path(rel: str) -> str:
    return str(settings.BASE_DIR / "static" / rel)


def weasyprint_available() -> tuple[bool, str]:
    try:
        import weasyprint  # noqa: F401
        return True, f"WeasyPrint {weasyprint.__version__}"
    except Exception as exc:  # noqa: BLE001 - missing native libraries raise OSError
        return False, f"WeasyPrint unavailable: {exc.__class__.__name__}"


def html_to_pdf(html: str) -> bytes:
    try:
        from weasyprint import HTML
    except Exception as exc:  # noqa: BLE001
        raise ReportError("WeasyPrint (and its native GTK/Pango libraries) is not installed. "
                          "See docs/PDF_CONFIGURATION.md.") from exc
    return HTML(string=html, base_url=str(settings.BASE_DIR / "static")).write_pdf()


def report_context(application, assessment, report_type: str) -> dict:
    snapshot = assessment.approved_snapshot or {}
    ctx = {"application": application, "assessment": assessment, "snapshot": snapshot,
           "logo_path": (settings.BASE_DIR / "static/images/flexc-logo.png").as_uri(), "generated_at": timezone.now(),
           "report_type": report_type}
    if report_type == GeneratedReport.Type.INTERNAL:
        ctx["data"] = assessment.data
        ctx["final"] = getattr(assessment, "final", None)
        ctx["approvals"] = assessment.approvals.select_related("user").all()
        ctx["all_approvals"] = [a for prev in application.assessments.order_by("version") for a in prev.approvals.all()]
    return ctx


def render_report_html(application, assessment, report_type: str, preview: bool = False) -> str:
    template = "reports/pdf_internal.html" if report_type == GeneratedReport.Type.INTERNAL else "reports/pdf_customer.html"
    ctx = report_context(application, assessment, report_type)
    ctx["preview"] = preview
    return render_to_string(template, ctx)


def merge_resume(report_pdf: bytes, resume) -> tuple[bytes, str]:
    """Append the candidate's PDF resume. Returns (pdf_bytes, note). Never raises on bad resumes."""
    from pypdf import PdfReader, PdfWriter

    if resume is None:
        return report_pdf, "No resume on file."
    try:
        with resume.file.open("rb") as fh:
            resume_bytes = fh.read()
        reader = PdfReader(io.BytesIO(resume_bytes))
        if reader.is_encrypted:
            return report_pdf, "Resume is password-protected and was not appended."
        writer = PdfWriter()
        writer.append(PdfReader(io.BytesIO(report_pdf)))
        writer.append(reader)
        out = io.BytesIO()
        writer.write(out)
        return out.getvalue(), ""
    except Exception as exc:  # noqa: BLE001 - corrupted file
        logger.warning("Resume merge failed: %s", exc.__class__.__name__)
        return report_pdf, "Resume could not be read and was not appended."


def current_approved_assessment(application):
    application.refresh_from_db()
    if not eligible(application):
        raise ReportError("Report preparation requires completed round decisions or an authorized rejection.")
    assessment = application.assessments.filter(is_current=True).first()
    if assessment is None or assessment.status != "APPROVED":
        raise ReportError("Reports can only be generated from a current, approved assessment.")
    return assessment


@transaction.atomic
def generate_report(application, report_type: str, user, include_resume: bool | None = None) -> GeneratedReport:
    application = workflow.CandidateApplication.objects.select_for_update().get(pk=application.pk)
    require(can_review_application(user, application))
    if report_type not in GeneratedReport.Type.values:
        raise ReportError("Unknown report type.")
    assessment = current_approved_assessment(application)
    cfg = ApplicationSettings.load()
    resume = _approved_resume(application, assessment)
    html = render_report_html(application, assessment, report_type)
    pdf = html_to_pdf(html)
    note = ""
    includes = False
    if report_type == GeneratedReport.Type.INTERNAL:
        pdf, note = merge_resume(pdf, resume)
        includes = not note
    if report_type == GeneratedReport.Type.CUSTOMER:
        want = cfg.append_resume_to_customer_report if include_resume is None else include_resume
        if want and cfg.combined_customer_pdf:
            pdf, note = merge_resume(pdf, resume)
            includes = not note
    last = (GeneratedReport.objects.select_for_update().filter(application=application, report_type=report_type)
            .aggregate(m=Max("version"))["m"] or 0)
    report = GeneratedReport(application=application, assessment=assessment, report_type=report_type,
                             version=last + 1, file_size=len(pdf), sha256=hashlib.sha256(pdf).hexdigest(),
                             includes_resume=includes, resume_note=note, generated_by=user)
    report.file.save("report.pdf", ContentFile(pdf), save=False)
    report.save()
    if report_type == GeneratedReport.Type.CUSTOMER:
        workflow.safe_transition(application, workflow.S.REPORT_GENERATED, user, f"Customer report v{report.version}")
    log_action(user, "report.generated", obj=report, application=application,
               detail={"from": "APPROVED", "to": report.status, "type": report_type, "version": report.version, "resume": includes})
    return report


def _approved_resume(application, assessment):
    if "resume_id" in assessment.approved_snapshot:
        return application.resumes.filter(pk=assessment.approved_snapshot["resume_id"]).first()
    # Older snapshots predate the resume reference. Never substitute a later upload.
    return application.resumes.filter(created_at__lte=assessment.approved_at).first()


def resume_attachment(application, assessment) -> dict | None:
    resume = _approved_resume(application, assessment)
    if resume is None:
        return None
    return {"path": resume.file.name, "filename": f"Resume_{application.candidate.display_name.replace(' ', '_')}.pdf"}


@transaction.atomic
def deliver_report(report: GeneratedReport, *, recipient_email: str, subject: str, body: str, method: str, user,
                   contact=None) -> tuple[ReportDelivery, str | None]:
    from apps.notifications.services import queue_email

    require(has_role(user, "ADMIN") or (has_role(user, "HR") and user.can_authorize_delivery))
    app = workflow.CandidateApplication.objects.select_for_update().get(pk=report.application_id)
    report.refresh_from_db()
    customer = app.requisition.customer
    if (report.application_id != app.pk or report.assessment.application_id != app.pk or not eligible(app)
            or method not in ReportDelivery.Method.values):
        raise ValidationError("Ineligible assessment or delivery method.")
    if contact:
        if not customer.contacts.filter(pk=contact.pk, email=recipient_email, is_authorized_recipient=True).exists():
            raise ValidationError("Choose an authorized customer contact.")
    elif recipient_email != customer.email:
        raise ValidationError("Choose the approved customer address.")
    if report.report_type != GeneratedReport.Type.CUSTOMER:
        raise ValidationError("Only customer reports can be delivered to customers.")
    if report.status != GeneratedReport.Status.VALID or report.assessment.status != "APPROVED" \
            or not report.assessment.is_current:
        raise ValidationError("This report is not based on the current approved assessment and cannot be delivered.")
    if report.deliveries.filter(recipient_email=recipient_email, method=method, subject=subject, body=body,
                                created_at__gte=timezone.now() - timedelta(minutes=2)).exclude(status="FAILED").exists():
        raise ValidationError("This delivery was already authorized recently.")
    cfg = ApplicationSettings.load()
    delivery = ReportDelivery.objects.create(report=report, contact=contact, recipient_email=recipient_email,
                                             subject=subject, body=body, method=method, authorized_by=user)
    raw = None
    attachments = []
    link = ""
    if method == ReportDelivery.Method.LINK:
        raw, digest = generate_token()
        token = ReportAccessToken.objects.create(report=report, token_hash=digest, created_by=user,
                                                 expires_at=timezone.now() + timedelta(hours=cfg.report_link_expiry_hours),
                                                 max_downloads=cfg.report_link_max_downloads)
        delivery.access_token = token
        delivery.save(update_fields=["access_token"])
        link = settings.APP_BASE_URL + reverse("reports:secure_download", args=[raw])
    else:
        attachments.append({"path": report.file.name, "filename": report.download_name})
        if not report.includes_resume and cfg.append_resume_to_customer_report and not cfg.combined_customer_pdf:
            extra = resume_attachment(report.application, report.assessment)
            if extra:
                attachments.append(extra)
    queue_email("customer_report", recipient_email, {
        "subject": subject, "body": body, "link": link, "candidate": report.application.candidate.display_name,
        "position": report.application.requisition.title,
        "expires_hours": cfg.report_link_expiry_hours}, attachments=attachments, contains_secret=bool(raw),
        related=delivery, dedupe_key=f"report-delivery:{delivery.pk}")
    log_action(user, "report.delivery_authorized", obj=report, application=report.application,
               detail={"recipient": recipient_email, "method": method, "from": "VALID", "to": delivery.status})
    from apps.notifications.services import notify, hr_users
    notify(hr_users(), "REPORT", "Customer delivery authorized", str(report),
           reverse("reports:application", args=[app.pk]))
    return delivery, raw


def mark_delivery(delivery_id: str, success: bool) -> None:
    delivery = ReportDelivery.objects.filter(pk=delivery_id).select_related("report__application").first()
    if delivery is None:
        return
    delivery.status = ReportDelivery.Status.DELIVERED if success else ReportDelivery.Status.FAILED
    delivery.delivered_at = timezone.now() if success else None
    delivery.save(update_fields=["status", "delivered_at", "updated_at"])
    if success:
        workflow.safe_transition(delivery.report.application, workflow.S.REPORT_DELIVERED, delivery.authorized_by,
                                 f"Report delivered to {delivery.recipient_email}")
    log_action(delivery.authorized_by, "report.delivered" if success else "report.delivery_failed",
               obj=delivery.report, application=delivery.report.application,
               detail={"recipient": delivery.recipient_email})
