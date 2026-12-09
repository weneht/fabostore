import logging

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import resolve_url
from django_htmx.http import HttpResponseClientRedirect

logger = logging.getLogger("common.middleware")

HEALTHCHECK_PATH = "/healthz/"


class HealthCheckMiddleware:
    """/healthz/ przed walidacją hosta, sesją i LoginRequiredMiddleware (healthcheck Dockera)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path != HEALTHCHECK_PATH:
            return self.get_response(request)
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except Exception:  # noqa: BLE001 — każdy błąd bazy = niezdrowa aplikacja
            logger.exception("Healthcheck: baza niedostępna")
            return JsonResponse({"status": "error", "db": False}, status=503)
        return JsonResponse({"status": "ok", "version": settings.VERSION_TAG})


class AppVersionHeaderMiddleware:
    """Dodaje X-App-Version — front może przeładować kartę po deployu."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.headers["X-App-Version"] = settings.VERSION_TAG
        return response


class HtmxLoginRedirectMiddleware:
    """HTMX nie może dostać 302 na LOGIN_URL — przekierowanie po stronie klienta."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        if getattr(request, "user", None) is not None and request.user.is_authenticated:
            return None
        if not getattr(view_func, "login_required", True):
            return None
        if not getattr(request, "htmx", False):
            return None
        redirect_response = redirect_to_login(request.get_full_path(), resolve_url(settings.LOGIN_URL))
        return HttpResponseClientRedirect(redirect_response.url)
