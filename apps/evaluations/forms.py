from django import forms
from django.forms import formset_factory

from apps.core.forms import BSForm, BSModelForm

from .models import EvaluationTemplate, InterviewFeedback, ProgressRecommendation, Recommendation

RATING_CHOICES = [("", "—"), (1, "1 – Poor"), (2, "2 – Basic"), (3, "3 – Good"), (4, "4 – Very Good"),
                  (5, "5 – Excellent")]


class TemplateForm(BSModelForm):
    class Meta:
        model = EvaluationTemplate
        fields = ["name", "job_role", "description", "is_active", "is_official"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}
        labels = {"is_official": "Official FlexC-approved template"}


class DuplicateForm(BSForm):
    new_name = forms.CharField(max_length=160, label="New template name")


class CompetencyRowForm(BSForm):
    name = forms.CharField(max_length=120, label="Competency")
    description = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))
    guidance = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}), label="Evaluation guidance")
    weight = forms.DecimalField(min_value=0, max_value=100, decimal_places=2, initial=1)
    is_mandatory = forms.BooleanField(required=False, label="Mandatory")
    display_order = forms.IntegerField(min_value=0, required=False, label="Order")


CompetencyFormSet = formset_factory(CompetencyRowForm, extra=1, can_delete=True)


class RatingScaleForm(BSForm):
    label_1 = forms.CharField(max_length=30, initial="Poor", label="1")
    label_2 = forms.CharField(max_length=30, initial="Basic", label="2")
    label_3 = forms.CharField(max_length=30, initial="Good", label="3")
    label_4 = forms.CharField(max_length=30, initial="Very Good", label="4")
    label_5 = forms.CharField(max_length=30, initial="Excellent", label="5")
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}), label="Version notes")


class FeedbackForm(BSModelForm):
    """Overall evaluation + mandatory evidence fields. Competency ratings are parsed separately."""

    class Meta:
        model = InterviewFeedback
        fields = ["overall_technical", "hands_on", "communication", "role_suitability", "key_strengths",
                  "technical_gaps", "practical_observations", "communication_assessment", "questions_asked", "supporting_evidence", "decision_reason",
                  "customer_recommendation", "recommendation_justification", "recommendation", "internal_comments"]
        widgets = {
            **{f: forms.Select(choices=RATING_CHOICES) for f in
               ["overall_technical", "hands_on", "communication", "role_suitability"]},
            **{f: forms.Textarea(attrs={"rows": 3}) for f in
               ["key_strengths", "technical_gaps", "practical_observations", "communication_assessment", "questions_asked", "supporting_evidence", "decision_reason",
                "customer_recommendation", "recommendation_justification", "internal_comments"]},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        choices = Recommendation if self.instance.assignment.round.is_final else ProgressRecommendation
        self.fields["recommendation"].choices = [("", "—"), *choices.choices]
        for field in self.fields.values():
            field.required = False
            field.widget.attrs.pop("required", None)


class ReopenForm(BSForm):
    reason = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), min_length=10, label="Reason for correction")
