from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import PasswordChangeForm, PasswordResetForm, SetPasswordForm

from apps.core.forms import BootstrapMixin

from .models import User


class LoginForm(BootstrapMixin, forms.Form):
    email = forms.EmailField(label="Employee email", widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "email"}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))
    remember_me = forms.BooleanField(required=False, label="Keep me signed in on this device")


class ProfileForm(BootstrapMixin, forms.Form):
    first_name = forms.CharField(max_length=80)
    last_name = forms.CharField(max_length=80, required=False)
    designation = forms.CharField(max_length=120, required=False)
    phone = forms.CharField(max_length=30, required=False)
    expertise = forms.CharField(required=False, help_text="Comma separated skills, e.g. Google ADK, RAG, GCP")


class StyledPasswordChangeForm(BootstrapMixin, PasswordChangeForm):
    pass


class StyledPasswordResetForm(BootstrapMixin, PasswordResetForm):
    email = forms.EmailField(label="Employee email", max_length=254)

    def get_users(self, email):
        return User.objects.filter(email__iexact=email, is_active=True)

    def send_mail(self, subject_template_name, email_template_name, context, from_email, to_email,
                  html_email_template_name=None):
        """Route the reset email through the database-backed queue."""
        from apps.notifications.services import queue_email

        queue_email(
            template_key="password_reset",
            to_email=to_email,
            context={"reset_url": f"{context['protocol']}://{context['domain']}/accounts/reset/{context['uid']}/{context['token']}/",
                     "user": context["user"]},
            dedupe_key=None,
            contains_secret=True,
            send_now=True,
        )


class StyledSetPasswordForm(BootstrapMixin, SetPasswordForm):
    pass


class ActivationForm(BootstrapMixin, forms.Form):
    first_name = forms.CharField(max_length=80, label="First name")
    last_name = forms.CharField(max_length=80, required=False, label="Last name")
    designation = forms.CharField(max_length=120)
    expertise = forms.CharField(help_text="Comma separated skills")
    password1 = forms.CharField(label="Password", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    password2 = forms.CharField(label="Confirm password", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean(self):
        data = super().clean()
        p1, p2 = data.get("password1"), data.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Passwords do not match.")
        if p1:
            try:
                password_validation.validate_password(p1, self.user)
            except forms.ValidationError as exc:
                self.add_error("password1", exc)
        return data
