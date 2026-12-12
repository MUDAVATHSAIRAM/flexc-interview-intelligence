"""Serving private files through authorised views only."""
import mimetypes
from pathlib import Path

from django.http import FileResponse, Http404


def private_file_response(field_file, download_name: str, inline: bool = True) -> FileResponse:
    if not field_file or not field_file.name:
        raise Http404("File not found")
    try:
        handle = field_file.open("rb")
    except (FileNotFoundError, OSError):
        raise Http404("File not found")
    content_type = mimetypes.guess_type(download_name)[0] or "application/octet-stream"
    response = FileResponse(handle, content_type=content_type, as_attachment=not inline,
                            filename=Path(download_name).name)
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    return response
