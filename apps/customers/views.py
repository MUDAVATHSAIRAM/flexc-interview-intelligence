from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.audit.services import log_action
from apps.core.permissions import hr_required
from apps.core.utils import apply_sort, paginate, querystring_without_page, search_filter

from .forms import ContactForm, CustomerForm
from .models import Customer, CustomerContact


@hr_required
def customer_list(request):
    qs = Customer.objects.annotate(req_count=Count("requisitions", distinct=True))
    q = request.GET.get("q", "").strip()
    qs = search_filter(qs, q, ["name", "contact_person", "email", "industry"])
    status = request.GET.get("status")
    if status == "active":
        qs = qs.filter(is_active=True)
    elif status == "inactive":
        qs = qs.filter(is_active=False)
    qs = apply_sort(qs, request.GET.get("sort"), {"name": "name", "created": "created_at", "reqs": "req_count"}, "name")
    return render(request, "hr/customer_list.html", {
        "page": paginate(request, qs), "q": q, "status": status, "qs": querystring_without_page(request),
        "breadcrumbs": [("Customers", None)]})


@hr_required
def customer_form(request, pk=None):
    customer = get_object_or_404(Customer, pk=pk) if pk else None
    form = CustomerForm(request.POST or None, instance=customer)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        if not customer:
            obj.created_by = request.user
        obj.updated_by = request.user
        obj.save()
        log_action(request.user, "customer.updated" if customer else "customer.created", obj=obj)
        messages.success(request, f"Customer '{obj.name}' saved.")
        return redirect("customers:detail", pk=obj.pk)
    return render(request, "hr/customer_form.html", {
        "form": form, "customer": customer,
        "breadcrumbs": [("Customers", "customers:list"), ("Edit" if customer else "Add customer", None)]})


@hr_required
def customer_detail(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    contact_form = ContactForm(request.POST or None)
    if request.method == "POST" and contact_form.is_valid():
        contact = contact_form.save(commit=False)
        contact.customer = customer
        if CustomerContact.objects.filter(customer=customer, email__iexact=contact.email).exists():
            messages.error(request, "A contact with this email already exists.")
        else:
            contact.save()
            log_action(request.user, "customer.contact_added", obj=customer, detail={"contact": contact.email})
            messages.success(request, "Contact added.")
            return redirect("customers:detail", pk=pk)
    reqs = customer.requisitions.select_related("job_role").annotate(app_count=Count("applications"))
    return render(request, "hr/customer_detail.html", {
        "customer": customer, "contact_form": contact_form, "requisitions": reqs,
        "breadcrumbs": [("Customers", "customers:list"), (customer.name, None)]})


@hr_required
@require_POST
def contact_delete(request, pk, contact_pk):
    contact = get_object_or_404(CustomerContact, pk=contact_pk, customer_id=pk)
    if contact.deliveries.exists():
        contact.is_authorized_recipient = False
        contact.save(update_fields=["is_authorized_recipient", "updated_at"])
        messages.info(request, "Contact has delivery history, so it was marked as not authorised instead of deleted.")
    else:
        contact.delete()
        messages.success(request, "Contact removed.")
    log_action(request.user, "customer.contact_removed", obj=contact.customer, detail={"contact": contact.email})
    return redirect("customers:detail", pk=pk)


@hr_required
@require_POST
def customer_toggle(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    customer.is_active = not customer.is_active
    customer.updated_by = request.user
    customer.save()
    log_action(request.user, "customer.activated" if customer.is_active else "customer.deactivated", obj=customer)
    messages.success(request, f"Customer {'activated' if customer.is_active else 'deactivated'}.")
    return redirect("customers:detail", pk=pk)
