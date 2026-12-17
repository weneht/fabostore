"""Publiczne API dla vendeck.com: formularz skanowania i wyceny (leady). Opis: docs/API_PUBLIC.md §2.

Bez sesji i CSRF. Ochrona: honeypot, minimalny czas wypełnienia (podpisany token), limit z IP, limit globalny,
walidacja zdjęć po zawartości, dozwolone ``Origin``. Walidacja i zapis — te same co w formularzu HTML
(``ScanLeadForm``, ``create_lead``).
"""

import logging

from django.conf import settings
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from apps.catalog.materials import LEAD_MATERIALS
from apps.leads import services
from apps.leads.forms import SCAN_COUNTRY, TOPIC_FORMS, ProductOrderForm, ScanLeadForm
from apps.leads.models import ScanLead
from apps.leads.products import LEAD_PRODUCTS
from common.images import ALLOWED_IMAGE_EXTENSIONS
from common.request import get_client_ip, get_user_agent

from .base import PublicAPIView

logger = logging.getLogger("apps.leads")

LANG_PARAM = OpenApiParameter(
    "lang", str, enum=["pl", "en", "de", "cs"], description="Język komunikatów i leada (domyślnie pl)"
)
TAGS = ["public"]


def _form_errors(form) -> dict:
    """Błędy formularza w formacie DRF: ``{"pole": ["komunikat"]}``, ogólne w ``non_field_errors``."""
    return {
        ("non_field_errors" if field == "__all__" else field): [error["message"] for error in errors]
        for field, errors in form.errors.get_json_data().items()
    }


def _guess_kind(data) -> str:
    """Rodzaj zgłoszenia do odpowiedzi udającej sukces (bot) — bez zapisu."""
    if data.get("product"):
        return ScanLead.Kind.ORDER
    if data.get("topic") in TOPIC_FORMS:
        return ScanLead.Kind.QUOTE
    has_place = data.get("street") or data.get("latitude")
    return ScanLead.Kind.SCAN if has_place else ScanLead.Kind.QUOTE


def _topics_config() -> list[dict]:
    """Tematy formularza z polami wymaganymi i opcjonalnymi (z formularzy, bez honeypota i zgody)."""
    topics = [{"slug": ScanLead.Topic.GENERAL.value}]
    for slug, form_class in TOPIC_FORMS.items():
        fields = [name for name in form_class().fields if name != "website"]
        required = [name for name in fields if form_class().fields[name].required]
        topics.append(
            {"slug": slug, "required": required, "optional": [name for name in fields if name not in required]}
        )
    return topics


class PublicLeadConfigView(PublicAPIView):
    """Konfiguracja formularza + token (pobierany przy wyświetleniu formularza; bez cache)."""

    cache_max_age = None

    @extend_schema(
        tags=TAGS,
        summary="Konfiguracja formularza leada i token",
        operation_id="public_lead_config",
        parameters=[LANG_PARAM],
        responses=inline_serializer(
            "PublicLeadConfig",
            {
                "form_token": serializers.CharField(),
                "min_fill_seconds": serializers.IntegerField(),
                "token_max_age_seconds": serializers.IntegerField(),
                "scan_available": serializers.BooleanField(),
                "default_country": serializers.CharField(),
                "max_photos": serializers.IntegerField(),
                "max_photo_mb": serializers.IntegerField(),
                "photo_extensions": serializers.ListField(child=serializers.CharField()),
                "materials": serializers.ListField(child=serializers.DictField()),
                "products": serializers.ListField(child=serializers.DictField()),
                "topics": serializers.ListField(child=serializers.DictField()),
                "map": serializers.DictField(),
            },
        ),
    )
    def get(self, request):
        scan_available = services.is_scan_available()
        return Response(
            {
                "form_token": services.make_form_token(),
                "min_fill_seconds": settings.LEAD_MIN_FILL_SECONDS,
                "token_max_age_seconds": settings.LEAD_FORM_TOKEN_MAX_AGE_SECONDS,
                "scan_available": scan_available,
                "default_country": SCAN_COUNTRY if scan_available else "",
                "max_photos": settings.LEAD_MAX_PHOTOS,
                "max_photo_mb": settings.UPLOAD_MAX_IMAGE_BYTES // (1024 * 1024),
                "photo_extensions": sorted(ALLOWED_IMAGE_EXTENSIONS),
                "materials": [
                    {"slug": m.slug, "name": str(m.name), "description": str(m.description)} for m in LEAD_MATERIALS
                ],
                "products": [{"slug": p.slug, "name": str(p.name), "asks_boat": p.asks_boat} for p in LEAD_PRODUCTS],
                "topics": _topics_config(),
                "map": {
                    "tile_url": settings.MAP_TILE_URL,
                    "attribution": settings.MAP_TILE_ATTRIBUTION,
                    "center": list(settings.MAP_DEFAULT_CENTER),
                    "zoom": settings.MAP_DEFAULT_ZOOM,
                },
            }
        )


class PublicLeadCreateView(PublicAPIView):
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        tags=TAGS,
        summary="Zgłoszenie: skanowanie, wycena lub zamówienie produktu (multipart)",
        operation_id="public_lead_create",
        parameters=[LANG_PARAM],
        request={"multipart/form-data": {"type": "object"}},
        responses={
            201: inline_serializer(
                "PublicLeadCreated",
                {
                    "ok": serializers.BooleanField(),
                    "kind": serializers.CharField(),
                    "topic": serializers.CharField(),
                    "has_email": serializers.BooleanField(),
                },
            ),
            400: OpenApiResponse(description='Błędy pól: {"pole": ["komunikat"]}, ogólne w non_field_errors'),
            403: OpenApiResponse(description="Niedozwolone Origin"),
            429: OpenApiResponse(description="Limit zgłoszeń (z IP lub globalny); nagłówek Retry-After"),
        },
    )
    def post(self, request):
        if request.headers.get("Origin") not in settings.CORS_ALLOWED_ORIGINS:
            return Response({"detail": _("Niedozwolone źródło żądania.")}, status=403)

        ip_address = get_client_ip(request)
        data, files = request.data, request.FILES
        topic = data.get("topic") or ScanLead.Topic.GENERAL.value
        if topic not in {t.value for t in ScanLead.Topic}:
            return Response({"topic": [_("Nieznany temat zgłoszenia.")]}, status=400)
        accepted = {"ok": True, "kind": _guess_kind(data), "topic": topic, "has_email": bool(data.get("email"))}

        # Bot: honeypot albo formularz wysłany szybciej niż człowiek — udajemy sukces, nic nie zapisujemy
        if data.get("website"):
            logger.info("Lead odrzucony (honeypot) ip=%s", ip_address)
            services.register_submission(ip_address=ip_address)
            return Response(accepted, status=201)
        try:
            age = services.form_token_age(data.get("form_token"))
        except services.FormTokenInvalid:
            return Response({"form_token": [_("Formularz wygasł. Odśwież stronę i wyślij go ponownie.")]}, status=400)
        if age < settings.LEAD_MIN_FILL_SECONDS:
            logger.info("Lead odrzucony (wysłany po %.1f s) ip=%s", age, ip_address)
            services.register_submission(ip_address=ip_address)
            return Response(accepted, status=201)

        if services.is_rate_limited(ip_address=ip_address):
            return Response(
                {"detail": _("Dostaliśmy zbyt wiele zgłoszeń z tego urządzenia. Spróbuj ponownie za chwilę.")},
                status=429,
                headers={"Retry-After": str(settings.LEAD_RATE_LIMIT_WINDOW_SECONDS)},
            )
        if services.is_globally_limited():
            services.notify_global_limit()
            return Response(
                {"detail": _("Mamy teraz bardzo dużo zgłoszeń. Spróbuj ponownie za godzinę albo zadzwoń do nas.")},
                status=429,
                headers={"Retry-After": "3600"},
            )

        # Pole ``product`` = zamówienie produktu (osobny formularz: bez łodzi, adres wymagany)
        if data.get("product"):
            form_class = ProductOrderForm
        else:
            form_class = TOPIC_FORMS.get(topic, ScanLeadForm)
        form = form_class(data, files)
        if not form.is_valid():
            return Response(_form_errors(form), status=400)
        lead = services.create_lead(
            form=form,
            photos=form.cleaned_data.get("photos") or [],
            ip_address=ip_address,
            user_agent=get_user_agent(request),
        )
        services.register_submission(ip_address=ip_address)
        logger.info("Lead z vendeck.com public_id=%s lang=%s", lead.public_id, get_language())
        return Response({"ok": True, "kind": lead.kind, "topic": lead.topic, "has_email": bool(lead.email)}, status=201)
