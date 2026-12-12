"""Template helpers used across the UI."""
from django import template
from django.utils.html import format_html

register = template.Library()

STATUS_COLOURS = {
    "REJECTED": "danger", "CLARIFICATION": "warning", "REASSESSMENT": "warning",
    "FEEDBACK_PENDING": "warning", "ASSIGNED": "primary", "IN_PROGRESS": "info", "REVIEW": "warning",
    # candidate lifecycle
    "INVITED": "info", "REGISTRATION_PENDING": "warning", "REGISTERED": "primary",
    "INTERVIEW_ASSIGNED": "primary", "INTERVIEW_SCHEDULED": "primary", "EVALUATION_IN_PROGRESS": "warning",
    "ASSESSMENT_COMPLETED": "info", "AWAITING_APPROVAL": "warning", "APPROVED": "success",
    "REPORT_GENERATED": "success", "REPORT_DELIVERED": "success", "INVITATION_EXPIRED": "secondary",
    "INVITATION_REVOKED": "secondary", "INTERVIEW_CANCELLED": "danger", "ON_HOLD": "secondary",
    "WITHDRAWN": "secondary", "CLOSED": "dark",
    # invitations / generic
    "PENDING": "warning", "SENT": "info", "USED": "success", "EXPIRED": "secondary", "REVOKED": "secondary",
    "DELIVERY_FAILED": "danger", "ACTIVE": "success", "INACTIVE": "secondary", "OPEN": "success",
    "CLOSED_REQ": "secondary", "DRAFT": "secondary", "SUBMITTED": "success", "REOPENED": "warning",
    "OVERDUE": "danger", "SCHEDULED": "primary", "COMPLETED": "success", "CANCELLED": "danger",
    "PROCESSING": "info", "FAILED": "danger", "PUBLISHED": "success", "ARCHIVED": "secondary",
    "PRELIMINARY": "warning", "READY": "info", "VALID": "success", "INVALIDATED": "secondary",
    "DELIVERED": "success", "NOT_DELIVERED": "secondary",
    # recommendations
    "STRONG_HIRE": "success", "HIRE": "primary", "HOLD": "warning", "REJECT": "danger",
}


@register.simple_tag
def status_badge(code, label=None):
    code = code or ""
    colour = STATUS_COLOURS.get(str(code), "secondary")
    text = label or str(code).replace("_", " ").title()
    return format_html('<span class="badge rounded-pill status-badge text-bg-{}">{}</span>', colour, text)


@register.filter
def get_item(mapping, key):
    try:
        return mapping.get(key)
    except AttributeError:
        return None


@register.filter
def rating_label(value):
    labels = {1: "Poor", 2: "Basic", 3: "Good", 4: "Very Good", 5: "Excellent"}
    if value in (None, ""):
        return "N/A"
    try:
        return labels.get(int(round(float(value))), "")
    except (TypeError, ValueError):
        return "N/A"


@register.filter
def fmt_rating(value):
    if value in (None, ""):
        return "N/A"
    try:
        return f"{float(value):.1f}"
    except (TypeError, ValueError):
        return "N/A"


@register.filter
def percent(value, total):
    try:
        return int(round(100 * float(value) / float(total))) if float(total) else 0
    except (TypeError, ValueError):
        return 0


@register.simple_tag(takes_context=True)
def sort_link(context, field, label):
    request = context["request"]
    params = request.GET.copy()
    current = params.get("sort", "")
    new = f"-{field}" if current == field else field
    params["sort"] = new
    params.pop("page", None)
    icon = ""
    if current == field:
        icon = ' <i class="bi bi-caret-up-fill small"></i>'
    elif current == f"-{field}":
        icon = ' <i class="bi bi-caret-down-fill small"></i>'
    return format_html('<a class="sort-link" href="?{}">{}{}</a>', params.urlencode(), label,
                       format_html(icon) if icon else "")


@register.simple_tag
def crumb_href(target):
    """Breadcrumb target: None, 'app:name' or ('app:name', arg)."""
    from django.urls import NoReverseMatch, reverse
    if not target:
        return ""
    try:
        if isinstance(target, (list, tuple)):
            return reverse(target[0], args=list(target[1:]))
        return reverse(target)
    except NoReverseMatch:
        return ""


@register.filter
def field_type(field):
    return field.field.widget.__class__.__name__


@register.filter
def initials(value):
    parts = str(value or "?").replace("@", " ").split()
    return "".join(p[0] for p in parts[:2]).upper()


@register.filter
def nl_list(value):
    return [line.strip(" -•\t") for line in str(value or "").splitlines() if line.strip(" -•\t")]
