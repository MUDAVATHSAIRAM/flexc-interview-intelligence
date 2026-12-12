"""Reusable validators: password strength, PDF uploads, email domains."""
from __future__ import annotations

import hashlib
import io
import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _


class PasswordStrengthValidator:
    """Require upper, lower, digit and symbol characters."""

    def validate(self, password, user=None):
        checks = [r"[A-Z]", r"[a-z]", r"\d", r"[^A-Za-z0-9]"]
        if not all(re.search(c, password or "") for c in checks):
            raise ValidationError(
                _("Password must contain upper-case, lower-case, a number and a symbol."),
                code="password_weak",
            )

    def get_help_text(self):
        return _("Use upper-case and lower-case letters, a number and a symbol.")


def validate_pdf_upload(uploaded_file, max_mb: int | None = None) -> str:
    """Validate an uploaded resume. Returns its SHA-256 hex digest.

    Checks: extension, size, PDF magic header, parsable by pypdf, not encrypted.
    """
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    max_mb = max_mb or settings.MAX_RESUME_SIZE_MB
    name = (uploaded_file.name or "").lower()
    if not name.endswith(".pdf"):
        raise ValidationError("Only PDF resumes are accepted.")
    if uploaded_file.size == 0:
        raise ValidationError("The uploaded file is empty.")
    if uploaded_file.size > max_mb * 1024 * 1024:
        raise ValidationError(f"The resume must be smaller than {max_mb} MB.")
    content_type = getattr(uploaded_file, "content_type", "application/pdf") or "application/pdf"
    if content_type not in {"application/pdf", "application/x-pdf", "application/octet-stream"}:
        raise ValidationError("The uploaded file is not a PDF document.")
    uploaded_file.seek(0)
    data = uploaded_file.read()
    uploaded_file.seek(0)
    if not data.startswith(b"%PDF-"):
        raise ValidationError("The uploaded file is not a valid PDF document.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ValidationError("Password-protected PDFs are not accepted. Please upload an unprotected file.")
        if len(reader.pages) == 0:
            raise ValidationError("The PDF has no pages.")
    except ValidationError:
        raise
    except (PdfReadError, Exception):  # noqa: BLE001 - any parse failure means corrupted
        raise ValidationError("The PDF appears to be corrupted and could not be read.")
    return hashlib.sha256(data).hexdigest()


def validate_employee_domain(email: str) -> None:
    from apps.core.models import ApplicationSettings

    domains = ApplicationSettings.load().domain_list
    if domains:
        domain = email.rsplit("@", 1)[-1].lower()
        if domain not in domains:
            raise ValidationError(f"Only employee emails from {', '.join(domains)} are allowed.")
