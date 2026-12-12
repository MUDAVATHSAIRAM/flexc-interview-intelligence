"""Notification center (42), automation settings (43), email configuration & testing (44)."""
from django.conf import settings
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required

from apps.audit.services import log_action
from apps.core.models import ApplicationSettings
from apps.core.permissions import admin_required, role_required
from apps.core.utils import paginate, querystring_without_page, search_filter

from .forms import AutomationSettingsForm, ReminderRuleFormSet, TestEmailForm
from .models import EmailDeliveryLog, EmailQueue, Notification, ReminderRule
from .services import process_job_id, process_queue, queue_email, retry_job


@login_required
def notification_center(request):
    qs = Notification.objects.filter(recipient=request.user)
    category = request.GET.get("category")
    if category:
        qs = qs.filter(category=category)
    if request.GET.get("unread") == "1":
        qs = qs.filter(is_read=False)
    return render(request, "hr/notifications.html", {
        "page": paginate(request, qs, 20), "categories": Notification.Category.choices, "category": category,
        "qs": querystring_without_page(request), "breadcrumbs": [("Notifications", None)]})


@login_required
@require_POST
def mark_read(request, pk):
    n = get_object_or_404(Notification, pk=pk, recipient=request.user)
    n.is_read = True
    n.read_at = timezone.now()
    n.save(update_fields=["is_read", "read_at", "updated_at"])
    if request.POST.get("go") and n.link_url.startswith("/"):
        return redirect(n.link_url)
    nxt = request.POST.get("next", "")
    if nxt and url_has_allowed_host_and_scheme(nxt, {request.get_host()}):
        return redirect(nxt)
    return redirect("notifications:center")


@login_required
@require_POST
def mark_all_read(request):
    Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True, read_at=timezone.now())
    messages.success(request, "All notifications marked as read.")
    return redirect("notifications:center")


@role_required("ADMIN", "HR")
def automation_settings(request):
    ReminderRule.ensure_defaults()
    cfg = ApplicationSettings.load()
    can_edit = request.user.role == "ADMIN" or request.user.is_superuser
    form = AutomationSettingsForm(request.POST or None, instance=cfg)
    formset = ReminderRuleFormSet(request.POST or None, queryset=ReminderRule.objects.all(), prefix="rules")
    if request.method == "POST":
        if not can_edit:
            messages.error(request, "Only system administrators can change automation settings.")
        elif form.is_valid() and formset.is_valid():
            form.save()
            formset.save()
            log_action(request.user, "settings.automation_updated", obj=cfg)
            messages.success(request, "Automation settings saved.")
            return redirect("notifications:automation")
    return render(request, "hr/automation_settings.html", {
        "form": form, "formset": formset, "can_edit": can_edit,
        "breadcrumbs": [("Settings", None), ("Automation", None)]})


@admin_required
def email_settings(request):
    test_form = TestEmailForm(request.POST or None, initial={"to_email": request.user.email})
    if request.method == "POST" and test_form.is_valid():
        job = queue_email("test_email", test_form.cleaned_data["to_email"], {"user": request.user}, send_now=False)
        process_job_id(job.pk)
        job.refresh_from_db()
        log_action(request.user, "email.test_sent", detail={"to": job.to_email, "status": job.status})
        if job.status == "SENT":
            messages.success(request, f"Test email delivered to the email backend for {job.to_email}.")
        else:
            messages.error(request, f"Test email failed: {job.last_error or job.status}")
        return redirect("notifications:email")
    backend = settings.EMAIL_BACKEND.rsplit(".", 2)[-2] if "." in settings.EMAIL_BACKEND else settings.EMAIL_BACKEND
    smtp_configured = bool(settings.EMAIL_HOST) if "smtp" in settings.EMAIL_BACKEND else None
    counts = {s: EmailQueue.objects.filter(status=s).count() for s in EmailQueue.Status.values}
    return render(request, "hr/email_settings.html", {
        "test_form": test_form, "backend": settings.EMAIL_BACKEND, "backend_short": backend,
        "smtp_configured": smtp_configured, "email_host": settings.EMAIL_HOST or "—", "email_port": settings.EMAIL_PORT,
        "use_tls": settings.EMAIL_USE_TLS, "from_email": settings.DEFAULT_FROM_EMAIL,
        "user_set": bool(settings.EMAIL_HOST_USER), "counts": counts,
        "breadcrumbs": [("Settings", None), ("Email configuration", None)]})


@role_required("ADMIN", "HR")
def email_logs(request):
    qs = EmailQueue.objects.all()
    q = request.GET.get("q", "").strip()
    qs = search_filter(qs, q, ["to_email", "subject", "template_key"])
    if request.GET.get("status"):
        qs = qs.filter(status=request.GET["status"])
    return render(request, "hr/email_logs.html", {
        "page": paginate(request, qs, 25), "q": q, "statuses": EmailQueue.Status.choices,
        "qs": querystring_without_page(request), "is_admin": request.user.role == "ADMIN" or request.user.is_superuser,
        "breadcrumbs": [("Settings", None), ("Email delivery logs", None)]})


@role_required("ADMIN", "HR")
def email_detail(request, pk):
    job = get_object_or_404(EmailQueue, pk=pk)
    return render(request, "hr/email_detail.html", {
        "job": job, "logs": EmailDeliveryLog.objects.filter(job=job),
        "breadcrumbs": [("Email delivery logs", "notifications:email_logs"), (f"#{job.pk}", None)]})


@admin_required
@require_POST
def email_retry(request, pk):
    job = get_object_or_404(EmailQueue, pk=pk)
    if job.related_type == "ReportDelivery" and not (request.user.role == "ADMIN" or request.user.can_authorize_delivery):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    if job.status != "FAILED":
        messages.error(request, "Only failed emails can be retried.")
    elif job.contains_secret:
        messages.error(request, "This email contained a one-time link and was redacted. Resend the invitation instead.")
    else:
        retry_job(job)
        process_job_id(job.pk)
        log_action(request.user, "email.retried", obj=job)
        messages.success(request, "Email re-queued.")
    return redirect("notifications:email_logs")


@admin_required
@require_POST
def process_now(request):
    result = process_queue()
    messages.success(request, f"Queue processed: {result['sent']} sent, {result['failed']} failed, "
                              f"{result['recovered']} recovered.")
    return redirect("notifications:email_logs")
