import logging

from django.conf import settings
from django.db import connection
from django.http import JsonResponse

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
    """Dodaje X-App-Version — wersja aplikacji widoczna w każdej odpowiedzi (diagnostyka po deployu)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.headers["X-App-Version"] = settings.VERSION_TAG
        return response
