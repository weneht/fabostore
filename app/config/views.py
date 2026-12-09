import logging

from django.conf import settings
from django.shortcuts import render

logger = logging.getLogger("django.security.csrf")


def handler400(request, exception):
    return render(request, "400.html", status=400)


def handler403(request, exception):
    return render(request, "403.html", status=403)


def handler404(request, exception):
    return render(request, "404.html", status=404)


def handler500(request):
    return render(request, "500.html", status=500)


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
    return render(request, "403.html", status=403)
