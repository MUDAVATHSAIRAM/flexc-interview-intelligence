"""Audit logging. Never pass raw tokens, passwords or secrets in `detail`."""
from __future__ import annotations

import logging

from .models import AuditLog

logger = logging.getLogger(__name__)
SENSITIVE_KEYS = {"password", "token", "raw_token", "secret", "smtp_password"}


def _clean(detail: dict | None) -> dict:
    if not detail:
        return {}
    return {k: ("***" if k.lower() in SENSITIVE_KEYS else (v if isinstance(v, (int, float, bool, type(None))) else str(v)[:500]))
            for k, v in detail.items()}


def log_action(user, action: str, obj=None, detail: dict | None = None, ip: str = "", application=None) -> AuditLog:
    application_id = None
    if application is not None:
        application_id = application.pk
    elif obj is not None and obj.__class__.__name__ == "CandidateApplication":
        application_id = obj.pk
    entry = AuditLog.objects.create(
        user=user if (user is not None and getattr(user, "is_authenticated", False)) else None,
        action=action,
        object_type=obj.__class__.__name__ if obj is not None else "",
        object_id=str(obj.pk) if obj is not None and obj.pk is not None else "",
        object_repr=str(obj)[:255] if obj is not None else "",
        related_application_id=application_id,
        detail=_clean(detail),
        ip_address=ip or "",
    )
    return entry
