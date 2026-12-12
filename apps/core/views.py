"""Error pages and System Administration (screen 47)."""
import shutil

from django import forms
from django.conf import settings
from django.contrib import messages
from django.db import connection
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.audit.services import log_action
from apps.core.forms import BSForm, BSModelForm
from apps.core.models import ApplicationSettings
from apps.core.permissions import admin_required


def error_403(request, exception=None):
    return render(request, "errors/403.html", status=403)


def error_404(request, exception=None):
    return render(request, "errors/404.html", status=404)


def error_500(request):
    return render(request, "errors/500.html", status=500)


def csrf_failure(request, reason=""):
    return render(request, "errors/csrf.html", status=403)


def session_expired(request):
    return render(request, "errors/session_expired.html", status=401)


class StaffUserForm(BSForm):
    email = forms.EmailField()
    first_name = forms.CharField(max_length=80)
    last_name = forms.CharField(max_length=80, required=False)
    role = forms.ChoiceField(choices=[("HR", "HR / Recruitment Administrator"), ("ADMIN", "System Administrator"),
                                      ("PANEL_LEAD", "Panel Lead"), ("INTERVIEWER", "Interviewer")])
    can_approve_assessments = forms.BooleanField(required=False)
    can_manage_templates = forms.BooleanField(required=False)
    can_authorize_delivery = forms.BooleanField(required=False)
    is_active = forms.BooleanField(required=False, initial=True)
    is_staff = forms.BooleanField(required=False, label="Django administration access")


class SystemSettingsForm(BSModelForm):
    class Meta:
        model = ApplicationSettings
        fields = ["allowed_email_domains", "data_retention_days", "privacy_notice"]
        widgets = {"privacy_notice": forms.Textarea(attrs={"rows": 5})}


def _health():
    from apps.notifications.models import EmailQueue
    from apps.reports.services import weasyprint_available

    db_ok = True
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
        db_version = connection.vendor
        if connection.vendor == "postgresql":
            major, minor = divmod(connection.pg_version, 10000)
            db_version = f"PostgreSQL {major}.{minor}"
    except Exception:  # noqa: BLE001
        db_ok, db_version = False, "unavailable"
    pdf_ok, pdf_info = weasyprint_available()
    usage = shutil.disk_usage(settings.PRIVATE_MEDIA_ROOT)
    return {
        "db_ok": db_ok, "db_vendor": db_version, "pdf_ok": pdf_ok, "pdf_info": pdf_info,
        "disk_free_gb": round(usage.free / 1e9, 1), "disk_total_gb": round(usage.total / 1e9, 1),
        "queue_pending": EmailQueue.objects.filter(status="PENDING").count(),
        "queue_failed": EmailQueue.objects.filter(status="FAILED").count(),
        "debug": settings.DEBUG, "email_backend": settings.EMAIL_BACKEND, "time_zone": settings.TIME_ZONE,
    }


@admin_required
def system_admin(request):
    from apps.accounts.models import User

    cfg = ApplicationSettings.load()
    form = SystemSettingsForm(request.POST or None, instance=cfg)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_action(request.user, "settings.system_updated", obj=cfg)
        messages.success(request, "System configuration saved.")
        return redirect("core:system")
    users = User.objects.filter(role__in=["ADMIN", "HR"]).order_by("role", "email")
    return render(request, "admin_portal/system.html", {
        "form": form, "users": users, "health": _health(),
        "role_matrix": ROLE_MATRIX, "breadcrumbs": [("System administration", None)]})


ROLE_MATRIX = [
    ("Manage HR accounts & system configuration", True, False, False, False),
    ("Customers, requisitions, candidates, invitations", True, True, False, False),
    ("Assign & schedule interviews, feedback tracking", True, True, False, False),
    ("Approve final assessments", True, "flag", "flag", False),
    ("Configure evaluation templates", True, "flag", False, False),
    ("Deliver customer reports", True, "flag", False, False),
    ("Review assigned panels / request corrections", True, True, True, False),
    ("Evaluate assigned candidates", False, False, True, True),
]


@admin_required
def user_form(request, pk=None):
    from apps.accounts.models import User

    user = get_object_or_404(User, pk=pk) if pk else None
    initial = {}
    if user:
        initial = {f: getattr(user, f) for f in ["email", "first_name", "last_name", "role", "can_approve_assessments",
                                                 "can_manage_templates", "can_authorize_delivery", "is_active", "is_staff"]}
    form = StaffUserForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        email = d["email"].lower()
        if User.objects.filter(email__iexact=email).exclude(pk=getattr(user, "pk", None)).exists():
            form.add_error("email", "A user with this email already exists.")
        elif user and user.pk == request.user.pk and (not d["is_active"] or d["role"] != "ADMIN"):
            form.add_error(None, "You cannot deactivate or demote your own administrator account.")
        else:
            created = user is None
            if created:
                user = User.objects.create_user(email=email, password=None)
            for f in ["first_name", "last_name", "role", "can_approve_assessments", "can_manage_templates",
                      "can_authorize_delivery", "is_active", "is_staff"]:
                setattr(user, f, d[f])
            user.email = email
            user.save()
            from apps.accounts.models import get_or_create_profile
            get_or_create_profile(user)
            log_action(request.user, "admin.user_created" if created else "admin.user_updated", obj=user,
                       detail={"role": user.role})
            if created:
                from apps.accounts.forms import StyledPasswordResetForm
                reset = StyledPasswordResetForm({"email": email})
                if reset.is_valid() and user.is_active:
                    reset.save(request=request, use_https=request.is_secure())
                messages.success(request, f"User {email} created. A password set-up email has been queued.")
            else:
                messages.success(request, "User updated.")
            return redirect("core:system")
    return render(request, "admin_portal/user_form.html", {
        "form": form, "edit_user": user,
        "breadcrumbs": [("System administration", "core:system"), ("Edit user" if user else "Add user", None)]})


@admin_required
@require_POST
def send_password_setup(request, pk):
    from apps.accounts.forms import StyledPasswordResetForm
    from apps.accounts.models import User

    user = get_object_or_404(User, pk=pk)
    form = StyledPasswordResetForm({"email": user.email})
    if form.is_valid():
        form.save(request=request, use_https=request.is_secure())
    log_action(request.user, "admin.password_link_sent", obj=user)
    messages.success(request, f"Password set-up email queued for {user.email}.")
    return redirect("core:system")
