from django.contrib import messages
from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render

from apps.audit.services import log_action
from apps.core.permissions import hr_required
from apps.core.utils import apply_sort, paginate, querystring_without_page, search_filter
from apps.customers.models import Customer
from apps.interviews.models import InterviewRound

from .forms import RequisitionForm, RoundFormSet
from .models import JobRequisition


@hr_required
def requisition_list(request):
    qs = JobRequisition.objects.select_related("customer", "job_role").annotate(app_count=Count("applications"))
    q = request.GET.get("q", "").strip()
    qs = search_filter(qs, q, ["code", "title", "customer__name", "job_role__name", "required_skills"])
    if request.GET.get("status"):
        qs = qs.filter(status=request.GET["status"])
    if request.GET.get("customer"):
        qs = qs.filter(customer_id=request.GET["customer"])
    qs = apply_sort(qs, request.GET.get("sort"), {"code": "code", "title": "title", "customer": "customer__name",
                                                   "created": "created_at", "apps": "app_count"}, "-created_at")
    return render(request, "hr/requisition_list.html", {
        "page": paginate(request, qs), "q": q, "qs": querystring_without_page(request),
        "customers": Customer.objects.all(), "statuses": JobRequisition.Status.choices,
        "breadcrumbs": [("Job requisitions", None)]})


@hr_required
@transaction.atomic
def requisition_form(request, pk=None):
    req = get_object_or_404(JobRequisition.objects.select_for_update(), pk=pk) if pk else None
    initial = {}
    if not req and request.GET.get("customer"):
        initial["customer"] = request.GET["customer"]
    form = RequisitionForm(request.POST or None, instance=req, initial=initial)
    rows = list(req.rounds.filter(is_active=True).values("sequence", "name", "description", "interview_type",
                "template_version", "approval_role", "feedback_hours", "required_interviewers")) if req else []
    rounds = RoundFormSet(request.POST or None, initial=rows or [{"sequence": 1}], prefix="rounds")
    valid = request.method == "POST" and form.is_valid()
    if form.locked and request.method == "POST" and any(k.startswith("rounds-") or k == "total_rounds" for k in request.POST):
        form.add_error(None, "The registered interview workflow is locked. Reload this page to edit other details.")
        valid = False
    if not form.locked and request.method == "POST":
        valid = rounds.is_valid() and valid
        if valid and len(rounds) != form.cleaned_data["total_rounds"]:
            form.add_error("total_rounds", "The number of configured rounds must match the total.")
            valid = False
    if valid:
        obj = form.save(commit=False)
        if not req:
            obj.created_by = request.user
        obj.updated_by = request.user
        obj.save()
        if not form.locked:
            obj.rounds.update(is_active=False)
            for row in rounds.cleaned_data:
                InterviewRound.objects.update_or_create(requisition=obj, name=row["name"],
                    defaults={**row, "is_active": True, "legacy_conflict": False})
            log_action(request.user, "workflow.updated" if req else "workflow.created", obj=obj,
                       detail={"from": rows, "to": rounds.cleaned_data})
        log_action(request.user, "requisition.updated" if req else "requisition.created", obj=obj)
        messages.success(request, f"Requisition {obj.code} saved.")
        return redirect("requisitions:detail", pk=obj.pk)
    return render(request, "hr/requisition_form.html", {
        "form": form, "requisition": req, "rounds": rounds,
        "breadcrumbs": [("Job requisitions", "requisitions:list"), ("Edit" if req else "Create requisition", None)]})


@hr_required
def requisition_detail(request, pk):
    req = get_object_or_404(JobRequisition.objects.select_related("customer", "job_role", "evaluation_template"), pk=pk)
    apps = req.applications.select_related("candidate").order_by("-updated_at")
    return render(request, "hr/requisition_detail.html", {
        "requisition": req, "applications": apps, "rounds": req.rounds.filter(is_active=True),
        "breadcrumbs": [("Job requisitions", "requisitions:list"), (req.code, None)]})
