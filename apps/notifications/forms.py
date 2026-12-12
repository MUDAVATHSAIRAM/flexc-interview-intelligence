from django import forms
from django.forms import modelformset_factory

from apps.core.forms import BSForm, BSModelForm
from apps.core.models import ApplicationSettings

from .models import ReminderRule


class AutomationSettingsForm(BSModelForm):
    class Meta:
        model = ApplicationSettings
        fields = ["candidate_invitation_hours", "interviewer_invitation_hours", "max_email_retries",
                  "report_delivery_method", "report_link_expiry_hours", "report_link_max_downloads",
                  "append_resume_to_customer_report", "combined_customer_pdf", "disagreement_threshold",
                  "min_weight_coverage"]


class ReminderRuleForm(BSModelForm):
    class Meta:
        model = ReminderRule
        fields = ["is_active", "offset_hours", "repeat_every_hours", "max_occurrences"]


ReminderRuleFormSet = modelformset_factory(ReminderRule, form=ReminderRuleForm, extra=0)


class TestEmailForm(BSForm):
    to_email = forms.EmailField(label="Send test email to")
