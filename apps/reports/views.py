"""Reports dashboard (25), previews (26–27), generation, download and customer delivery (28)."""
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.audit.services import log_action
from apps.candidates.models import CandidateApplication
from apps.core.files import private_file_response
from apps.core.models import ApplicationSettings
from apps.core.permissions import can_review_application, has_role, hr_required, require, review_required
from apps.core.ratelimit import client_ip, is_rate_limited
from apps.core.tokens import hash_token
from apps.core.utils import paginate, querystring_without_page, search_filter

from . import services
from .forms import DeliveryForm
from .models import GeneratedReport, ReportAccessToken, ReportDelivery


def can_deliver(user) -> bool:
    return has_role(user, "ADMIN") or (has_role(user, "HR") and user.can_authorize_delivery)


@hr_required
def dashboard(request):
    qs = GeneratedReport.objects.select_related("application__candidate", "application__requisition", "generated_by")
    q = request.GET.get("q", "").strip()
    qs = search_filter(qs, q, ["application__candidate__full_name", "application__requisition__code"])
    if request.GET.get("type"):
        qs = qs.filter(report_type=request.GET["type"])
    if request.GET.get("status"):
        qs = qs.filter(status=request.GET["status"])
    ready = CandidateApplication.objects.filter(status="APPROVED", interview_status__in=["COMPLETED", "REJECTED"]).select_related("candidate", "requisition")
    return render(request, "reports/dashboard.html", {
        "page": paginate(request, qs), "q": q, "qs": querystring_without_page(request), "ready": ready,
        "breadcrumbs": [("Reports", None)]})


def _app(request, pk):
    app = get_object_or_404(CandidateApplication.objects.select_related("candidate", "requisition__customer"), pk=pk)
    require(can_review_application(request.user, app))
    return app


@review_required
def application_reports(request, pk):
    app = _app(request, pk)
    assessment = app.assessments.filter(is_current=True).first()
    reports = app.reports.select_related("generated_by").prefetch_related("deliveries")
    available, info = services.weasyprint_available()
    return render(request, "reports/application_reports.html", {
        "application": app, "assessment": assessment, "reports": reports, "pdf_available": available, "pdf_info": info,
        "approved": app.report_eligible and assessment is not None and assessment.status == "APPROVED", "settings_obj": ApplicationSettings.load(),
        "can_deliver": can_deliver(request.user),
        "breadcrumbs": [("Reports", "reports:dashboard"), (app.candidate.display_name, None)]})


@review_required
def preview(request, pk, report_type):
    app = _app(request, pk)
    report_type = report_type.upper()
    if report_type not in GeneratedReport.Type.values:
        raise Http404
    try:
        assessment = services.current_approved_assessment(app)
    except services.ReportError as exc:
        messages.error(request, str(exc))
        return redirect("reports:application", pk=pk)
    html = services.render_report_html(app, assessment, report_type, preview=True)
    log_action(request.user, "report.previewed", obj=app, detail={"type": report_type})
    return render(request, "reports/preview.html", {
        "application": app, "report_html": html, "report_type": report_type,
        "breadcrumbs": [("Reports", "reports:dashboard"), (app.candidate.display_name, ("reports:application", app.pk)),
                        ("Internal preview" if report_type == "INTERNAL" else "Customer preview", None)]})


@review_required
@require_POST
def generate(request, pk):
    app = _app(request, pk)
    report_type = request.POST.get("report_type", "").upper()
    if report_type not in GeneratedReport.Type.values:
        raise Http404
    include_resume = request.POST.get("include_resume") == "on" if "resume_choice" in request.POST else None
    try:
        report = services.generate_report(app, report_type, request.user, include_resume=include_resume)
    except (services.ReportError, ValidationError) as exc:
        messages.error(request, str(exc))
    else:
        msg = f"{report.get_report_type_display()} v{report.version} generated."
        if report.resume_note:
            msg += f" Note: {report.resume_note}"
        messages.success(request, msg)
    return redirect("reports:application", pk=pk)


@review_required
def download(request, report_pk):
    report = get_object_or_404(GeneratedReport.objects.select_related("application"), pk=report_pk)
    require(can_review_application(request.user, report.application))
    inline = request.GET.get("inline") == "1"
    log_action(request.user, "report.previewed" if inline else "report.downloaded", obj=report, application=report.application)
    return private_file_response(report.file, report.download_name, inline=inline)


@hr_required
def deliver(request, pk):
    app = _app(request, pk)
    if not can_deliver(request.user):
        raise PermissionDenied
    if not app.report_eligible:
        messages.error(request, "This interview requires a terminal review before customer delivery.")
        return redirect("reports:application", pk=pk)
    cfg = ApplicationSettings.load()
    customer = app.requisition.customer
    initial = {
        "subject": f"Candidate assessment report: {app.candidate.display_name} – {app.requisition.title}",
        "body": (f"Dear {customer.contact_person},\n\nPlease find the approved FlexC assessment report for "
                 f"{app.candidate.display_name} for the position of {app.requisition.title}.\n\n"
                 "This report is confidential and intended only for the named recipient.\n\nRegards,\nFlexC HR"),
        "method": cfg.report_delivery_method,
    }
    form = DeliveryForm(request.POST or None, application=app, initial=initial)
    latest = form.fields["report"].queryset.order_by("-version").first()
    if latest and not form.is_bound:
        form.initial["report"] = latest.pk
    if request.method == "POST" and form.is_valid():
        email, contact = form.resolve_recipient()
        try:
            delivery, raw = services.deliver_report(
                form.cleaned_data["report"], recipient_email=email, subject=form.cleaned_data["subject"],
                body=form.cleaned_data["body"], method=form.cleaned_data["method"], user=request.user, contact=contact)
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
        else:
            messages.success(request, f"Report delivery to {email} authorised and queued.")
            if raw and settings.SHOW_DEV_LINKS:
                from django.urls import reverse
                messages.info(request, "Development only – secure link: " + settings.APP_BASE_URL +
                              reverse("reports:secure_download", args=[raw]))
            return redirect("reports:application", pk=pk)
    history = ReportDelivery.objects.filter(report__application=app).select_related("report", "authorized_by")
    return render(request, "reports/deliver.html", {
        "application": app, "form": form, "history": history, "customer": customer,
        "breadcrumbs": [("Reports", "reports:dashboard"), (app.candidate.display_name, ("reports:application", app.pk)),
                        ("Deliver to customer", None)]})


@hr_required
def delivery_history(request):
    qs = ReportDelivery.objects.select_related("report__application__candidate", "authorized_by")
    q = request.GET.get("q", "").strip()
    qs = search_filter(qs, q, ["recipient_email", "report__application__candidate__full_name"])
    return render(request, "reports/delivery_history.html", {
        "page": paginate(request, qs), "q": q, "qs": querystring_without_page(request),
        "breadcrumbs": [("Reports", "reports:dashboard"), ("Delivery history", None)]})


def secure_download(request, token):
    """Public, token-protected customer download. Counts downloads and honours expiry/revocation."""
    if is_rate_limited(f"rpt:{client_ip(request)}", settings.TOKEN_RATE_LIMIT, settings.TOKEN_RATE_WINDOW):
        return render(request, "errors/link_invalid.html", status=429)
    access = ReportAccessToken.objects.select_related("report__application__candidate").filter(
        token_hash=hash_token(token)).first()
    if access is None or not access.is_usable:
        return render(request, "errors/link_invalid.html", status=410)
    ReportAccessToken.objects.filter(pk=access.pk).update(download_count=access.download_count + 1,
                                                          last_accessed_at=timezone.now())
    log_action(None, "report.secure_download", obj=access.report, application=access.report.application,
               ip=client_ip(request))
    return private_file_response(access.report.file, access.report.download_name, inline=False)


@hr_required
@require_POST
def revoke_link(request, token_pk):
    access = get_object_or_404(ReportAccessToken, pk=token_pk)
    access.revoked = True
    access.save(update_fields=["revoked", "updated_at"])
    log_action(request.user, "report.link_revoked", obj=access.report, application=access.report.application)
    messages.success(request, "Secure download link revoked.")
    return redirect("reports:application", pk=access.report.application_id)
