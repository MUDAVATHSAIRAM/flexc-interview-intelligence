from django import forms

from apps.core.forms import BSForm
from apps.core.validators import validate_employee_domain
from apps.requisitions.models import JobRequisition

VALIDITY_CHOICES = [(24, "24 hours"), (48, "48 hours"), (72, "3 days"), (168, "7 days"), (336, "14 days")]


class CandidateInviteForm(BSForm):
    email = forms.EmailField(label="Candidate email")
    requisition = forms.ModelChoiceField(queryset=JobRequisition.objects.none(), label="Customer / requisition")
    validity_hours = forms.TypedChoiceField(choices=VALIDITY_CHOICES, coerce=int, initial=48, label="Link validity")
    message = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}), label="Optional message",
                              max_length=1000)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["requisition"].queryset = JobRequisition.objects.filter(status="OPEN").select_related("customer")
        self.fields["requisition"].label_from_instance = lambda r: f"{r.customer.name} · {r.code} · {r.title}"


class CandidateRegistrationForm(BSForm):
    """Public candidate form. Email and requisition come from the invitation and cannot be changed."""
    full_name = forms.CharField(max_length=160)
    phone = forms.CharField(max_length=30)
    total_experience_years = forms.DecimalField(label="Total experience (years)", min_value=0, max_value=60,
                                                decimal_places=1)
    relevant_experience_years = forms.DecimalField(label="Relevant experience (years)", min_value=0, max_value=60,
                                                   decimal_places=1)
    current_company = forms.CharField(max_length=160, required=False)
    current_designation = forms.CharField(max_length=160, required=False)
    technical_skills = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), help_text="Comma separated",
                                       max_length=2000)
    resume = forms.FileField(help_text="PDF only", widget=forms.ClearableFileInput(attrs={"accept": "application/pdf"}))
    privacy_consent = forms.BooleanField(label="I have read the privacy notice and consent to FlexC processing my data.")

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


class InterviewerInviteForm(BSForm):
    email = forms.EmailField(label="Employee email")
    role = forms.ChoiceField(choices=[("INTERVIEWER", "Interviewer"), ("PANEL_LEAD", "Panel lead")], initial="INTERVIEWER")
    designation = forms.CharField(max_length=120, required=False)
    expertise = forms.CharField(required=False, help_text="Comma separated skills")
    validity_hours = forms.TypedChoiceField(choices=VALIDITY_CHOICES, coerce=int, initial=48, label="Invitation validity")

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        validate_employee_domain(email)
        return email
