"""Authentication screens: login, logout, password reset, profile."""
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.audit.services import log_action
from apps.core.ratelimit import client_ip, is_rate_limited, reset

from .forms import (LoginForm, ProfileForm, StyledPasswordChangeForm, StyledPasswordResetForm,
                    StyledSetPasswordForm)
from .models import get_or_create_profile
from .services import expertise_text, update_profile


def role_home_url(user) -> str:
    from django.urls import reverse

    if user.role == "INTERVIEWER":
        return reverse("dashboard:interviewer")
    if user.role == "PANEL_LEAD":
        return reverse("dashboard:panel")
    if user.role == "ADMIN" or user.is_superuser:
        return reverse("dashboard:hr")
    return reverse("dashboard:hr")


def login_view(request):
    if request.user.is_authenticated:
        return redirect(role_home_url(request.user))
    form = LoginForm(request.POST or None)
    ip = client_ip(request)
    if request.method == "POST":
        email = (request.POST.get("email") or "").lower()
        limit_key = f"login:{ip}:{email}"
        if is_rate_limited(limit_key, settings.LOGIN_RATE_LIMIT, settings.LOGIN_RATE_WINDOW, increment=False):
            messages.error(request, "Too many sign-in attempts. Please wait a few minutes and try again.")
            log_action(None, "auth.login_blocked", detail={"email": email}, ip=ip)
        elif form.is_valid():
            user = authenticate(request, email=form.cleaned_data["email"], password=form.cleaned_data["password"])
            if user is None:
                is_rate_limited(limit_key, settings.LOGIN_RATE_LIMIT, settings.LOGIN_RATE_WINDOW)
                messages.error(request, "Invalid email or password.")
                log_action(None, "auth.login_failed", detail={"email": email}, ip=ip)
            else:
                login(request, user)
                reset(limit_key)
                if not form.cleaned_data.get("remember_me"):
                    request.session.set_expiry(0)  # browser session only
                log_action(user, "auth.login", obj=user, ip=ip)
                next_url = request.POST.get("next") or request.GET.get("next")
                if next_url and url_has_allowed_host_and_scheme(next_url, {request.get_host()},
                                                                require_https=request.is_secure()):
                    return redirect(next_url)
                return redirect(role_home_url(user))
    return render(request, "authentication/login.html", {"form": form, "next": request.GET.get("next", "")})


@require_POST
def logout_view(request):
    if request.user.is_authenticated:
        log_action(request.user, "auth.logout", obj=request.user, ip=client_ip(request))
    logout(request)
    messages.info(request, "You have been signed out.")
    return redirect("accounts:login")


class PasswordResetView(auth_views.PasswordResetView):
    template_name = "authentication/forgot_password.html"
    form_class = StyledPasswordResetForm
    success_url = reverse_lazy("accounts:password_reset_done")

    def form_valid(self, form):
        ip = client_ip(self.request)
        if is_rate_limited(f"pwreset:{ip}", 5, 3600):
            # Same generic response – never disclose rate limiting per account.
            return redirect(self.success_url)
        return super().form_valid(form)


class PasswordResetDoneView(auth_views.PasswordResetDoneView):
    template_name = "authentication/forgot_password_done.html"


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = "authentication/reset_password.html"
    form_class = StyledSetPasswordForm
    success_url = reverse_lazy("accounts:password_reset_complete")


class PasswordResetCompleteView(auth_views.PasswordResetCompleteView):
    template_name = "authentication/reset_password_complete.html"


@login_required
def profile_view(request):
    user = request.user
    profile = get_or_create_profile(user)
    initial = {"first_name": user.first_name, "last_name": user.last_name, "designation": profile.designation,
               "phone": profile.phone, "expertise": expertise_text(user)}
    form = ProfileForm(request.POST if request.POST.get("form") == "profile" else None, initial=initial)
    pw_form = StyledPasswordChangeForm(user, request.POST if request.POST.get("form") == "password" else None)
    if request.method == "POST":
        if request.POST.get("form") == "profile" and form.is_valid():
            update_profile(user, **form.cleaned_data)
            log_action(user, "account.profile_updated", obj=user)
            messages.success(request, "Profile updated.")
            return redirect("accounts:profile")
        if request.POST.get("form") == "password" and pw_form.is_valid():
            pw_form.save()
            update_session_auth_hash(request, pw_form.user)
            log_action(user, "account.password_changed", obj=user)
            messages.success(request, "Password changed.")
            return redirect("accounts:profile")
    return render(request, "authentication/profile.html",
                  {"form": form, "pw_form": pw_form, "profile": profile, "breadcrumbs": [("My profile", None)]})
