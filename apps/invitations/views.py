"""Invitation screens: candidate invitations (HR + public portal) and interviewer activation."""
from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.forms import ActivationForm
from apps.audit.services import log_action
from apps.candidates.models import CandidateApplication
from apps.candidates.services import register_candidate
from apps.core.models import ApplicationSettings
from apps.core.permissions import hr_required
from apps.core.ratelimit import client_ip, is_rate_limited
from apps.core.tokens import hash_token
from apps.core.utils import paginate, querystring_without_page, search_filter
from apps.notifications.services import hr_users, notify, queue_email

from . import services
from .forms import CandidateInviteForm, CandidateRegistrationForm, InterviewerInviteForm
from .models import CandidateInvitation, InterviewerInvitation, InvitationStatus


def _dev_link(request, label, link):
    if settings.SHOW_DEV_LINKS:
        messages.info(request, f"Development only – {label}: {link}")


# ------------------------------------------------------------------ HR: candidate invitations
@hr_required
def invite_candidate(request):
    initial = {"validity_hours": ApplicationSettings.load().candidate_invitation_hours}
    if request.GET.get("requisition"):
        initial["requisition"] = request.GET["requisition"]
    form = CandidateInviteForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        if is_rate_limited(f"invite:{request.user.pk}", 60, 3600):
            messages.error(request, "Invitation limit reached. Please try again later.")
        else:
            try:
                inv, raw = services.create_candidate_invitation(
                    requisition=form.cleaned_data["requisition"], email=form.cleaned_data["email"],
                    hours=form.cleaned_data["validity_hours"], message=form.cleaned_data["message"], user=request.user)
            except services.InvitationError as exc:
                form.add_error(None, str(exc))
            else:
                messages.success(request, f"Invitation sent to {inv.email}.")
                _dev_link(request, "candidate registration link", services.candidate_link(raw))
                return redirect("invitations:candidate_list")
    return render(request, "hr/invite_candidate.html", {
        "form": form, "breadcrumbs": [("Candidates", "candidates:list"), ("Invite candidate", None)]})


@hr_required
def candidate_invitation_list(request):
    qs = CandidateInvitation.objects.select_related("requisition", "requisition__customer", "application")
    q = request.GET.get("q", "").strip()
    qs = search_filter(qs, q, ["email", "requisition__code", "requisition__title"])
    status = request.GET.get("status")
    now = timezone.now()
    open_statuses = [InvitationStatus.PENDING, InvitationStatus.SENT, InvitationStatus.DELIVERY_FAILED]
    if status == "EXPIRED":
        qs = qs.filter(status=InvitationStatus.EXPIRED) | qs.filter(status__in=open_statuses, expires_at__lte=now)
    elif status in (InvitationStatus.PENDING, InvitationStatus.SENT, InvitationStatus.DELIVERY_FAILED):
        qs = qs.filter(status=status, expires_at__gt=now)
    elif status:
        qs = qs.filter(status=status)
    return render(request, "hr/invitation_list.html", {
        "page": paginate(request, qs.order_by("-created_at")), "q": q, "status": status,
        "statuses": InvitationStatus.choices, "qs": querystring_without_page(request),
        "breadcrumbs": [("Candidates", "candidates:list"), ("Invitation tracking", None)]})


@hr_required
@require_POST
def resend_candidate_invitation(request, pk):
    inv = get_object_or_404(CandidateInvitation, pk=pk)
    try:
        new, raw = services.resend_candidate_invitation(inv, request.user)
    except services.InvitationError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"A new invitation was sent to {new.email}. The previous link no longer works.")
        _dev_link(request, "candidate registration link", services.candidate_link(raw))
    return redirect("invitations:candidate_list")


@hr_required
@require_POST
def revoke_candidate_invitation(request, pk):
    inv = get_object_or_404(CandidateInvitation, pk=pk)
    try:
        services.revoke_candidate_invitation(inv, request.user)
        messages.success(request, "Invitation revoked.")
    except services.InvitationError as exc:
        messages.error(request, str(exc))
    return redirect("invitations:candidate_list")


# ------------------------------------------------------------------ Public candidate portal
def _invalid(request, reason="invalid"):
    return render(request, "candidate/invalid_invitation.html", {"reason": reason}, status=410 if reason != "rate" else 429)


def candidate_register(request, token):
    ip = client_ip(request)
    if is_rate_limited(f"token:{ip}", settings.TOKEN_RATE_LIMIT, settings.TOKEN_RATE_WINDOW):
        return _invalid(request, "rate")
    inv = services.get_candidate_invitation(token)
    if inv is None:
        return _invalid(request)
    if not inv.is_usable:
        return _invalid(request, "used" if inv.status == InvitationStatus.USED else "expired")
    app_settings = ApplicationSettings.load()
    form = CandidateRegistrationForm(request.POST or None, request.FILES or None)
    if request.method == "GET" and inv.first_opened_at is None:
        CandidateInvitation.objects.filter(pk=inv.pk).update(first_opened_at=timezone.now())
        if inv.application_id:
            from apps.candidates.workflow import safe_transition
            safe_transition(inv.application, "REGISTRATION_PENDING", None, "Candidate opened the invitation")
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                locked = CandidateInvitation.objects.select_for_update().get(token_hash=hash_token(token))
                if not locked.is_usable:  # concurrent duplicate submission
                    return _invalid(request, "used")
                data = dict(form.cleaned_data, email=locked.email)
                application = register_candidate(data=data, requisition=locked.requisition,
                                                 resume_file=form.cleaned_data["resume"], user=None,
                                                 method="INVITATION", application=locked.application)
                locked.status = InvitationStatus.USED
                locked.used_at = timezone.now()
                locked.application = application
                locked.save(update_fields=["status", "used_at", "application", "updated_at"])
                queue_email("candidate_confirmation", locked.email, {
                    "name": application.candidate.full_name, "reference": application.reference,
                    "position": locked.requisition.title}, dedupe_key=f"cand-confirm:{locked.pk}")
                link = reverse("candidates:detail", args=[application.pk])
                notify(hr_users(), "REGISTRATION", f"Registration completed: {application.candidate.full_name}",
                       f"{application.candidate.full_name} registered for {locked.requisition.code}.", link)
                for hr in hr_users():
                    queue_email("registration_completed_hr", hr.email, {
                        "candidate": application.candidate.full_name, "requisition": locked.requisition,
                        "link": settings.APP_BASE_URL + link}, dedupe_key=f"reg-hr:{locked.pk}:{hr.pk}")
        except (ValueError, ValidationError) as exc:
            form.add_error(None, str(exc))
        else:
            request.session["registration_reference"] = application.reference
            log_action(None, "invitation.candidate_used", obj=locked, application=application, ip=ip)
            return redirect("invitations:register_success")
    return render(request, "candidate/register.html", {
        "form": form, "invitation": inv, "requisition": inv.requisition, "privacy_notice": app_settings.privacy_notice,
        "max_mb": settings.MAX_RESUME_SIZE_MB})


def candidate_register_success(request):
    reference = request.session.pop("registration_reference", None)
    if not reference:
        return _invalid(request, "used")
    return render(request, "candidate/register_success.html", {"reference": reference})


# ------------------------------------------------------------------ Interviewer invitations
@hr_required
def invite_interviewer(request):
    form = InterviewerInviteForm(request.POST or None,
                                 initial={"validity_hours": ApplicationSettings.load().interviewer_invitation_hours})
    if request.method == "POST" and form.is_valid():
        if is_rate_limited(f"invite:{request.user.pk}", 60, 3600):
            messages.error(request, "Invitation limit reached. Please try again later.")
        else:
            try:
                inv, raw = services.create_interviewer_invitation(
                    email=form.cleaned_data["email"], designation=form.cleaned_data["designation"],
                    expertise=form.cleaned_data["expertise"], hours=form.cleaned_data["validity_hours"],
                    user=request.user, role=form.cleaned_data["role"])
            except services.InvitationError as exc:
                form.add_error("email", str(exc))
            else:
                messages.success(request, f"Invitation sent to {inv.email}.")
                _dev_link(request, "interviewer activation link", services.interviewer_link(raw))
                return redirect("interviewers:list")
    return render(request, "hr/invite_interviewer.html", {
        "form": form, "breadcrumbs": [("Interviewers", "interviewers:list"), ("Invite interviewer", None)]})


@hr_required
@require_POST
def resend_interviewer_invitation(request, user_pk):
    inv = InterviewerInvitation.objects.filter(user_id=user_pk).order_by("-created_at").first()
    if inv is None:
        messages.error(request, "No invitation exists for this user.")
    else:
        try:
            new, raw = services.resend_interviewer_invitation(inv, request.user)
            messages.success(request, f"Invitation re-sent to {new.email}. The previous link no longer works.")
            _dev_link(request, "interviewer activation link", services.interviewer_link(raw))
        except services.InvitationError as exc:
            messages.error(request, str(exc))
    return redirect(request.POST.get("next") or "interviewers:list")


def interviewer_activation(request, token):
    ip = client_ip(request)
    if is_rate_limited(f"token:{ip}", settings.TOKEN_RATE_LIMIT, settings.TOKEN_RATE_WINDOW):
        return _invalid(request, "rate")
    inv = services.get_interviewer_invitation(token)
    if inv is None:
        return _invalid(request)
    if not inv.is_usable:
        return _invalid(request, "used" if inv.status == InvitationStatus.USED else "expired")
    from apps.accounts.models import get_or_create_profile
    from apps.accounts.services import expertise_text
    profile = get_or_create_profile(inv.user)
    form = ActivationForm(request.POST or None, user=inv.user, initial={
        "first_name": inv.user.first_name, "last_name": inv.user.last_name, "designation": profile.designation,
        "expertise": expertise_text(inv.user)})
    if request.method == "POST" and form.is_valid():
        try:
            services.activate_interviewer(token, form.cleaned_data)
        except services.InvitationError:
            return _invalid(request, "used")
        return render(request, "authentication/activation_done.html", {"email": inv.email})
    return render(request, "authentication/activate.html", {"form": form, "invitation": inv})
