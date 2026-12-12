from django import forms

from apps.core.forms import BSForm, BSModelForm
from apps.interviews.models import InterviewRound
from apps.evaluations.models import EvaluationTemplateVersion
from apps.evaluations.models import EvaluationTemplate

from .models import JobRequisition


class RequisitionForm(BSModelForm):
    total_rounds = forms.IntegerField(label="Total number of interview rounds", min_value=1, initial=1)

    class Meta:
        model = JobRequisition
        fields = ["customer", "job_role", "title", "description", "min_experience_years", "max_experience_years",
                  "required_skills", "evaluation_template", "positions", "status"]
        widgets = {"description": forms.Textarea(attrs={"rows": 4}), "required_skills": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.customers.models import Customer
        self.fields["customer"].queryset = Customer.objects.filter(is_active=True) | (
            Customer.objects.filter(pk=self.instance.customer_id) if self.instance.pk else Customer.objects.none())
        self.fields["evaluation_template"].queryset = EvaluationTemplate.objects.filter(
            is_active=True, versions__status="PUBLISHED").distinct()
        self.fields["evaluation_template"].help_text = "Only templates with a published version are listed."
        self.locked = self.instance.pk and self.instance.applications.exclude(interview_status="PENDING").exists()
        if self.instance.pk:
            self.initial["total_rounds"] = self.instance.rounds.filter(is_active=True).count()
        if self.locked:
            for name in ("customer", "job_role", "evaluation_template", "total_rounds"):
                self.fields[name].disabled = True
            self.fields["evaluation_template"].queryset = EvaluationTemplate.objects.filter(
                pk=self.instance.evaluation_template_id)

    def clean(self):
        data = super().clean()
        lo, hi = data.get("min_experience_years"), data.get("max_experience_years")
        if lo is not None and hi is not None and hi < lo:
            self.add_error("max_experience_years", "Maximum experience must be greater than the minimum.")
        return data


class RoundForm(BSForm):
    sequence = forms.IntegerField(min_value=1, widget=forms.NumberInput(attrs={"readonly": True}))
    name = forms.CharField(max_length=80, label="Round name")
    interview_type = forms.CharField(max_length=80, initial="Technical")
    template_version = forms.ModelChoiceField(label="Evaluation template", queryset=EvaluationTemplateVersion.objects.filter(
        status="PUBLISHED", template__is_active=True, competencies__isnull=False).select_related("template").distinct())
    required_interviewers = forms.IntegerField(min_value=1, max_value=2147483647, initial=1, label="Minimum interviewers")
    approval_role = forms.ChoiceField(choices=InterviewRound.Authority.choices, initial="EITHER")
    feedback_hours = forms.IntegerField(min_value=1, max_value=2147483647, required=False, label="Feedback deadline in hours after interview")
    description = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))


class RoundSet(forms.BaseFormSet):
    def clean(self):
        if any(self.errors):
            return
        names = set()
        for i, form in enumerate(self.forms, 1):
            row = form.cleaned_data
            if row.get("sequence") != i or not row.get("name"):
                raise forms.ValidationError("Complete every round in sequence starting at 1.")
            name = row["name"].casefold()
            if name in names:
                raise forms.ValidationError("Use a different name for each round.")
            names.add(name)


RoundFormSet = forms.formset_factory(RoundForm, formset=RoundSet, extra=0, min_num=1, validate_min=True)
