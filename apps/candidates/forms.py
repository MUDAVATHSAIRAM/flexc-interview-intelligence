from django import forms

from apps.accounts.models import User
from apps.core.forms import BSForm
from apps.requisitions.models import JobRequisition

from .models import CandidateApplication


class ManualRegistrationForm(BSForm):
    full_name = forms.CharField(max_length=160)
    email = forms.EmailField()
    phone = forms.CharField(max_length=30)
    total_experience_years = forms.DecimalField(label="Total experience (years)", min_value=0, max_value=60, decimal_places=1)
    relevant_experience_years = forms.DecimalField(label="Relevant experience (years)", min_value=0, max_value=60,
                                                   decimal_places=1)
    current_company = forms.CharField(max_length=160, required=False)
    current_designation = forms.CharField(max_length=160, required=False)
    technical_skills = forms.CharField(widget=forms.Textarea(attrs={"rows": 2}), help_text="Comma separated")
    requisition = forms.ModelChoiceField(queryset=JobRequisition.objects.none(), label="Job requisition")
    resume = forms.FileField(help_text="PDF only", widget=forms.ClearableFileInput(attrs={"accept": "application/pdf"}))
    hr_notes = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), required=False, label="Internal HR notes")
    confirm_duplicate = forms.BooleanField(required=False, label="I have reviewed the possible duplicates and want to continue")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["requisition"].queryset = JobRequisition.objects.filter(status="OPEN").select_related("customer")
        self.fields["requisition"].label_from_instance = lambda r: f"{r.customer.name} · {r.code} · {r.title}"

    def clean(self):
        data = super().clean()
        total, relevant = data.get("total_experience_years"), data.get("relevant_experience_years")
        if total is not None and relevant is not None and relevant > total:
            self.add_error("relevant_experience_years", "Relevant experience cannot exceed total experience.")
        return data

    def clean_resume(self):
        from apps.core.validators import validate_pdf_upload
        f = self.cleaned_data["resume"]
        validate_pdf_upload(f)
        return f


class ResumeUploadForm(BSForm):
    resume = forms.FileField(widget=forms.ClearableFileInput(attrs={"accept": "application/pdf"}))

    def clean_resume(self):
        from apps.core.validators import validate_pdf_upload
        f = self.cleaned_data["resume"]
        validate_pdf_upload(f)
        return f


class StatusForm(BSForm):
    status = forms.ChoiceField(choices=[])
    note = forms.CharField(max_length=255, required=False)

    def __init__(self, *args, application=None, **kwargs):
        super().__init__(*args, **kwargs)
        from .workflow import ALLOWED_TRANSITIONS, MANUAL_STATUSES
        allowed = ALLOWED_TRANSITIONS.get(application.status, set())
        choices = [(s, CandidateApplication.Status(s).label) for s in MANUAL_STATUSES if s in allowed]
        if application.report_eligible:
            choices = [(s, label) for s, label in choices if s == "CLOSED"]
        if application.interview_status == "ACTIVE" and application.stages.filter(
                status__in=["AWAITING_APPROVAL", "ON_HOLD", "CLARIFICATION", "REASSESSMENT"]).exists():
            choices = [(s, label) for s, label in choices if s != "ON_HOLD"]
        if application.interview_status == "REVIEW":
            choices = []
        if application.status == "ON_HOLD" and application.interview_status != "REVIEW" and application.status_before_hold:
            prev = application.status_before_hold
            choices.insert(0, (prev, f"Resume ({CandidateApplication.Status(prev).label})"))
        self.fields["status"].choices = choices


class PanelLeadForm(BSForm):
    panel_lead = forms.ModelChoiceField(queryset=User.objects.filter(role="PANEL_LEAD", is_active=True), required=False)


class HRNotesForm(BSForm):
    hr_notes = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), required=False, label="Internal HR notes")
