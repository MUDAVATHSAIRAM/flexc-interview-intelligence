from django.shortcuts import render

from apps.core.permissions import role_required
from apps.core.utils import paginate, querystring_without_page, search_filter

from .models import AuditLog


@role_required("ADMIN", "HR")
def audit_list(request):
    qs = AuditLog.objects.select_related("user")
    q = request.GET.get("q", "").strip()
    qs = search_filter(qs, q, ["action", "object_type", "object_repr", "user__email"])
    action = request.GET.get("action")
    if action:
        qs = qs.filter(action__startswith=action)
    if request.GET.get("date_from"):
        qs = qs.filter(timestamp__date__gte=request.GET["date_from"])
    if request.GET.get("date_to"):
        qs = qs.filter(timestamp__date__lte=request.GET["date_to"])
    prefixes = sorted({a.split(".")[0] for a in AuditLog.objects.values_list("action", flat=True).distinct()[:500]})
    return render(request, "hr/audit_list.html", {
        "page": paginate(request, qs, 25), "q": q, "prefixes": prefixes, "qs": querystring_without_page(request),
        "breadcrumbs": [("Audit history", None)],
    })
