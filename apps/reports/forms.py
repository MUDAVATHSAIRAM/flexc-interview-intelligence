from django import forms

from apps.core.forms import BSForm

from .models import GeneratedReport, ReportDelivery


class DeliveryForm(BSForm):
    report = forms.ModelChoiceField(queryset=GeneratedReport.objects.none(), label="Approved report")
    recipient = forms.ChoiceField(label="Customer contact / recipient email")
    subject = forms.CharField(max_length=255)
    body = forms.CharField(widget=forms.Textarea(attrs={"rows": 6}), label="Email body")
    method = forms.ChoiceField(choices=ReportDelivery.Method.choices, label="Delivery method")
    confirm = forms.BooleanField(label="I authorise sending this approved report to the recipient above.")

    def __init__(self, *args, application=None, **kwargs):
        super().__init__(*args, **kwargs)
        customer = application.requisition.customer
        self.fields["report"].queryset = GeneratedReport.objects.filter(
            application=application, report_type="CUSTOMER", status="VALID")
        self.fields["report"].label_from_instance = lambda r: f"Customer report v{r.version} ({r.created_at:%d %b %Y %H:%M})"
        choices = [(f"customer:{customer.email}", f"{customer.contact_person} <{customer.email}> (primary)")]
        for c in customer.contacts.filter(is_authorized_recipient=True):
            choices.append((f"contact:{c.pk}", f"{c.name} <{c.email}>"))
        self.fields["recipient"].choices = choices
        self.customer = customer

    def resolve_recipient(self):
        value = self.cleaned_data["recipient"]
        kind, _, ref = value.partition(":")
        if kind == "contact":
            contact = self.customer.contacts.get(pk=ref, is_authorized_recipient=True)
            return contact.email, contact
        return self.customer.email, None
