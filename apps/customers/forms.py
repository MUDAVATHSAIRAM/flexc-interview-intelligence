from apps.core.forms import BSModelForm

from .models import Customer, CustomerContact


class CustomerForm(BSModelForm):
    class Meta:
        model = Customer
        fields = ["name", "industry", "contact_person", "email", "phone", "notes", "is_active"]


class ContactForm(BSModelForm):
    class Meta:
        model = CustomerContact
        fields = ["name", "email", "designation", "is_authorized_recipient"]
