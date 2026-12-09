"""Strony błędów: JSON dla API, minimalny HTML dla reszty (admin)."""

import logging

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render

logger = logging.getLogger("django.security.csrf")

_MESSAGES = {
    400: "Nieprawidłowe żądanie.",
    403: "Brak dostępu.",
    404: "Nie znaleziono.",
    500: "Błąd serwera.",
}


def _error(request, status: int):
    message = _MESSAGES[status]
    if request.path.startswith("/api/"):
        return JsonResponse({"detail": message}, status=status)
    return render(request, "error.html", {"status": status, "message": message}, status=status)


def handler400(request, exception):
    return _error(request, 400)


def handler403(request, exception):
    return _error(request, 403)


def handler404(request, exception):
    return _error(request, 404)


def handler500(request):
    return _error(request, 500)


def csrf_failure(request, reason=""):
    """403 CSRF z logiem powodu (Origin / cookie / token)."""
    logger.warning(
        "CSRF failure path=%s reason=%s origin=%s has_csrf_cookie=%s is_secure=%s host=%s",
        request.path,
        reason,
        request.META.get("HTTP_ORIGIN"),
        settings.CSRF_COOKIE_NAME in request.COOKIES,
        request.is_secure(),
        request.get_host(),
    )
    return _error(request, 403)
