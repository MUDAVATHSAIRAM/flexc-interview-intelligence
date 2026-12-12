from django import forms

from apps.core.forms import BSForm


class InterviewerEditForm(BSForm):
    first_name = forms.CharField(max_length=80, required=False)
    last_name = forms.CharField(max_length=80, required=False)
    role = forms.ChoiceField(choices=[("INTERVIEWER", "Interviewer"), ("PANEL_LEAD", "Panel lead")])
    designation = forms.CharField(max_length=120, required=False)
    phone = forms.CharField(max_length=30, required=False)
    expertise = forms.CharField(required=False, help_text="Comma separated skills")
    max_weekly_interviews = forms.IntegerField(min_value=0, max_value=50, required=False)
    can_approve_assessments = forms.BooleanField(required=False, label="Can approve final assessments (panel leads)")
