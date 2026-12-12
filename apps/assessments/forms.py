from django import forms

from apps.core.forms import BSForm, BSModelForm

from .models import FinalRecommendation

SCORE_ATTRS = {"step": "0.1", "min": "1", "max": "5"}


class FinalRecommendationForm(BSModelForm):
    confirm = forms.BooleanField(label="I confirm this final recommendation is my own human decision and may be "
                                       "shared with the customer as shown.")

    class Meta:
        model = FinalRecommendation
        fields = ["overall_technical", "hands_on", "communication", "role_suitability", "profile_summary",
                  "approved_strengths", "approved_improvements", "recommendation", "justification",
                  "customer_recommendation"]
        widgets = {
            "overall_technical": forms.NumberInput(attrs=SCORE_ATTRS), "hands_on": forms.NumberInput(attrs=SCORE_ATTRS),
            "communication": forms.NumberInput(attrs=SCORE_ATTRS), "role_suitability": forms.NumberInput(attrs=SCORE_ATTRS),
            "profile_summary": forms.Textarea(attrs={"rows": 3}), "approved_strengths": forms.Textarea(attrs={"rows": 4}),
            "approved_improvements": forms.Textarea(attrs={"rows": 4}), "justification": forms.Textarea(attrs={"rows": 3}),
            "customer_recommendation": forms.Textarea(attrs={"rows": 3}),
        }

    def clean_justification(self):
        value = self.cleaned_data["justification"].strip()
        if len(value) < 20:
            raise forms.ValidationError("A justification of at least 20 characters is mandatory.")
        return value


class ReasonForm(BSForm):
    reason = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), min_length=10)
