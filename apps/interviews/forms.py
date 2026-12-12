from datetime import timedelta
from zoneinfo import available_timezones

from django import forms
from django.utils import timezone

from apps.accounts.models import User
from apps.core.forms import BSForm, DateInput, TimeInput

from . import progression as flow
from .models import InterviewRound, InterviewSchedule

COMMON_TZ = ["Asia/Kolkata", "UTC", "America/New_York", "America/Chicago", "America/Los_Angeles", "Europe/London",
             "Europe/Berlin", "Asia/Singapore", "Asia/Dubai", "Australia/Sydney"]


class AssignForm(BSForm):
    round = forms.ModelChoiceField(queryset=InterviewRound.objects.none(), label="Interview round")
    interviewers = forms.ModelMultipleChoiceField(queryset=User.objects.none(), widget=forms.CheckboxSelectMultiple,
                                                  label="Active interviewers")
    feedback_due_at = forms.DateTimeField(label="Feedback due", widget=forms.DateTimeInput(attrs={"type": "datetime-local"}),
                                          input_formats=["%Y-%m-%dT%H:%M"])
    competencies = forms.ModelMultipleChoiceField(queryset=None, required=False, widget=forms.CheckboxSelectMultiple,
                                                  label="Assigned competencies (optional)")

    def __init__(self, *args, application=None, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.evaluations.models import TemplateCompetency
        stage = flow.current(application)
        if stage and stage.status in flow.ASSIGNABLE:
            self.fields["round"].queryset = application.requisition.rounds.filter(pk=stage.round_id)
            self.initial["round"] = stage.round_id
            if stage.round.feedback_hours:
                self.fields["feedback_due_at"].help_text = f"Scheduling resets this to {stage.round.feedback_hours} hours after the interview."
        self.fields["interviewers"].queryset = User.objects.filter(role__in=["INTERVIEWER", "PANEL_LEAD"], is_active=True)
        version = stage.round.template_version if stage else None
        self.fields["competencies"].queryset = (version.competencies.select_related("competency") if version
                                                else TemplateCompetency.objects.none())
        self.fields["competencies"].label_from_instance = lambda tc: tc.competency.name
        if not self.is_bound:
            self.initial.setdefault("feedback_due_at", (timezone.localtime() + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M"))

    def clean_feedback_due_at(self):
        value = self.cleaned_data["feedback_due_at"]
        if value < timezone.now():
            raise forms.ValidationError("The due date must be in the future.")
        return value


class ScheduleForm(BSForm):
    round = forms.ModelChoiceField(queryset=InterviewRound.objects.none(), label="Interview round")
    interview_date = forms.DateField(widget=DateInput())
    start_time = forms.TimeField(widget=TimeInput())
    end_time = forms.TimeField(widget=TimeInput())
    time_zone = forms.ChoiceField(choices=[], initial="Asia/Kolkata")
    mode = forms.ChoiceField(choices=InterviewSchedule.Mode.choices, label="Interview mode")
    meeting_link = forms.URLField(required=False, assume_scheme="https")
    location = forms.CharField(required=False, max_length=255, label="Physical location")
    notify_candidate = forms.BooleanField(required=False, initial=True, label="Email the candidate")
    notify_interviewers = forms.BooleanField(required=False, initial=True, label="Email the interviewers")

    def __init__(self, *args, application=None, **kwargs):
        super().__init__(*args, **kwargs)
        stage = flow.current(application) if application else None
        if stage and stage.status in flow.SCHEDULABLE and flow.can_book(stage, flow.panel(stage)):
            self.fields["round"].queryset = application.requisition.rounds.filter(pk=stage.round_id)
            self.initial["round"] = stage.round_id
        zones = COMMON_TZ + sorted(z for z in available_timezones() if z not in COMMON_TZ and "/" in z)
        self.fields["time_zone"].choices = [(z, z) for z in zones]

    def clean(self):
        data = super().clean()
        if data.get("start_time") and data.get("end_time") and data["end_time"] <= data["start_time"]:
            self.add_error("end_time", "End time must be after the start time.")
        if data.get("mode") == "VIDEO" and not data.get("meeting_link"):
            self.add_error("meeting_link", "A meeting link is required for video interviews.")
        if data.get("mode") == "IN_PERSON" and not data.get("location"):
            self.add_error("location", "A location is required for in-person interviews.")
        return data

    def schedule_data(self) -> dict:
        d = self.cleaned_data
        return {k: d[k] for k in ["interview_date", "start_time", "end_time", "time_zone", "mode", "meeting_link",
                                  "location", "notify_candidate", "notify_interviewers"]}


class CancelForm(BSForm):
    reason = forms.CharField(widget=forms.Textarea(attrs={"rows": 2}), min_length=5)


class ReassignForm(BSForm):
    interviewer = forms.ModelChoiceField(queryset=User.objects.filter(role__in=["INTERVIEWER", "PANEL_LEAD"], is_active=True))
    reason = forms.CharField(max_length=255)


class DecisionForm(BSForm):
    revision = forms.IntegerField(widget=forms.HiddenInput)
    status = forms.ChoiceField(choices=flow.R.choices, widget=forms.HiddenInput)
    justification = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), label="Private decision justification")
    customer_summary = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}),
                                       label="Customer-facing round summary for approval or rejection")
    instructions = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}),
                                   label="Instructions shared with interviewers for clarification or reassessment")
    target = forms.ModelChoiceField(queryset=None, required=False, empty_label="All assigned interviewers",
                                    label="Clarification recipient")
    confirm = forms.BooleanField(required=False, label="I confirm rejection and termination of all remaining rounds.")

    def clean_confirm(self):
        if self.cleaned_data.get("status") == flow.R.REJECTED and self.data.get("confirm") != "on":
            raise forms.ValidationError("Check the confirmation box to terminate this interview.")
        return self.cleaned_data["confirm"]

    def __init__(self, *args, stage, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial["revision"] = stage.revision
        self.fields["target"].queryset = flow.panel(stage)
        self.fields["target"].label_from_instance = lambda a: str(a.interviewer)


class ReviewFilter(BSForm):
    customer = forms.CharField(required=False)
    requisition = forms.CharField(required=False, label="Requisition ID or title")
    role = forms.CharField(required=False, label="Job role")
    candidate = forms.CharField(required=False)
    interview_round = forms.CharField(required=False, label="Round name or number")
    interviewer = forms.CharField(required=False)
    status = forms.ChoiceField(required=False, choices=[("", "All statuses"), *flow.R.choices])
    start = forms.DateField(required=False, widget=DateInput(), label="Updated from")
    end = forms.DateField(required=False, widget=DateInput(), label="Updated through")
