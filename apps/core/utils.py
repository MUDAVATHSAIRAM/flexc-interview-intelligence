"""Helpers for list screens: search, sort, paginate and CSV export."""
from __future__ import annotations

import csv

from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse


def search_filter(queryset, query: str, fields: list[str]):
    if not query:
        return queryset
    condition = Q()
    for field in fields:
        condition |= Q(**{f"{field}__icontains": query})
    return queryset.filter(condition)


def apply_sort(queryset, sort: str | None, allowed: dict[str, str], default: str):
    if sort:
        desc = sort.startswith("-")
        key = sort.lstrip("-")
        if key in allowed:
            return queryset.order_by(("-" if desc else "") + allowed[key])
    return queryset.order_by(default)


def paginate(request, queryset, per_page: int = 15):
    paginator = Paginator(queryset, per_page)
    return paginator.get_page(request.GET.get("page"))


def querystring_without_page(request) -> str:
    params = request.GET.copy()
    params.pop("page", None)
    return params.urlencode()


def sanitize_csv(value) -> str:
    """Protect against CSV/formula injection when the file is opened in Excel."""
    text = "" if value is None else str(value)
    if text[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def csv_response(filename: str, header: list[str], rows) -> HttpResponse:
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(header)
    for row in rows:
        writer.writerow([sanitize_csv(v) for v in row])
    return response


def client_meta(request) -> str:
    from apps.core.ratelimit import client_ip

    return client_ip(request) if request else ""
