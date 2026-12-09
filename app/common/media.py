"""Serwowanie plików prywatnych: X-Accel-Redirect (nginx), presigned URL (S3) lub FileResponse (DEV)."""

from __future__ import annotations

import mimetypes
from urllib.parse import quote

from django.conf import settings
from django.http import FileResponse, HttpResponse, HttpResponseRedirect


def serve_private_file(field_file, *, download_name: str | None = None) -> HttpResponse:
    """Zwraca odpowiedź z plikiem prywatnym niezależnie od backendu storage."""
    name = download_name or field_file.name.rsplit("/", 1)[-1]
    content_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
    disposition = f"inline; filename*=UTF-8''{quote(name)}"

    if settings.MEDIA_STORAGE == "s3":
        return HttpResponseRedirect(field_file.url)

    if settings.USE_X_ACCEL_REDIRECT:
        response = HttpResponse(content_type=content_type)
        response["X-Accel-Redirect"] = settings.PRIVATE_MEDIA_INTERNAL_PREFIX + quote(field_file.name)
        response["Content-Disposition"] = disposition
        return response

    response = FileResponse(field_file.open("rb"), content_type=content_type)
    response["Content-Disposition"] = disposition
    return response
