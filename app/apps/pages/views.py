from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.templatetags.static import static
from django.utils import translation
from django.utils.html import format_html
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_GET, require_POST
from django.views.i18n import set_language

from apps.catalog.models import BoatBrand
from theme.vendeck_brand import BACKGROUND_COLOR, THEME_COLOR

# Zmiana wersji wymusza odświeżenie cache service workera
SW_CACHE_VERSION = f"fabostore-{settings.VERSION_TAG}"


@login_not_required
def home(request):
    brands = BoatBrand.objects.with_published_models().order_by("name")
    return render(request, "pages/home.html", {"brands": brands})


def _privacy_value(value: str, placeholder: str):
    """Wartość z ustawień albo wyraźnie oznaczone pole do uzupełnienia."""
    if value:
        return value
    return format_html('<mark class="bg-warning-bg px-1 text-warning">[{}]</mark>', placeholder)


@login_not_required
def privacy(request):
    is_en = (translation.get_language() or "pl").startswith("en")
    fill = "fill in" if is_en else "uzupełnij"
    name_label = "company name" if is_en else "nazwa firmy"
    address_label = "address" if is_en else "adres"
    context = {
        "controller": {
            "name": _privacy_value(settings.PRIVACY_CONTROLLER_NAME, f"{fill}: {name_label}"),
            "address": _privacy_value(settings.PRIVACY_CONTROLLER_ADDRESS, f"{fill}: {address_label}"),
            "tax_id": settings.PRIVACY_CONTROLLER_TAX_ID,
            "email": _privacy_value(settings.PRIVACY_CONTACT_EMAIL, f"{fill}: e-mail"),
            "email_raw": settings.PRIVACY_CONTACT_EMAIL,
            "phone": settings.PRIVACY_CONTACT_PHONE,
        },
        "hosting_provider": settings.PRIVACY_HOSTING_PROVIDER,
        "email_provider": settings.PRIVACY_EMAIL_PROVIDER,
        "retention_years": settings.PRIVACY_LEAD_RETENTION_YEARS,
        "login_attempt_days": settings.LOGIN_ATTEMPT_RETENTION_DAYS,
        "updated": settings.PRIVACY_POLICY_UPDATED,
        "cookies": {
            "session": settings.SESSION_COOKIE_NAME,
            "csrf": settings.CSRF_COOKIE_NAME,
            "language": settings.LANGUAGE_COOKIE_NAME,
        },
    }
    content = "pages/privacy/content_en.html" if is_en else "pages/privacy/content_pl.html"
    return render(request, "pages/privacy.html", {**context, "content_template": content})


@login_not_required
@require_GET
def offline(request):
    return render(request, "pages/offline.html")


@login_not_required
@require_GET
@cache_control(max_age=3600)
def manifest(request):
    data = {
        "name": "VENDECK — katalog pokładów",
        "short_name": "VENDECK",
        "description": "Katalog pokładów do łodzi",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait",
        "background_color": BACKGROUND_COLOR,
        "theme_color": THEME_COLOR,
        "lang": "pl",
        "icons": [
            {"src": static("img/icon-192.png"), "sizes": "192x192", "type": "image/png"},
            {"src": static("img/icon-512.png"), "sizes": "512x512", "type": "image/png"},
            {
                "src": static("img/icon-maskable-512.png"),
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
    }
    return JsonResponse(data, content_type="application/manifest+json")


@login_not_required
@require_GET
@cache_control(no_cache=True)
def service_worker(request):
    """Service worker musi być serwowany z roota, żeby mieć scope „/”."""
    # Cache statyk tylko w PROD: tam nazwy plików mają hash (ManifestStaticFilesStorage).
    # W DEV nazwy są stałe, więc cache-first podawałby stare CSS/JS.
    cache_static = not settings.DEBUG
    precache = ["/offline/"]
    if cache_static:
        precache += [
            static("css/styles.css"),
            static("js/htmx.min.js"),
            static("js/alpine.min.js"),
            static("img/icon-192.png"),
        ]
    # Inna nazwa cache w DEV — aktywacja nowego SW usuwa stary cache ze statykami
    cache_version = SW_CACHE_VERSION if cache_static else f"{SW_CACHE_VERSION}-nostatic"
    context = {"cache_version": cache_version, "precache": precache, "cache_static": cache_static}
    content = render(request, "pages/sw.js", context).content
    response = HttpResponse(content, content_type="application/javascript")
    response["Service-Worker-Allowed"] = "/"
    return response


@login_not_required
@require_GET
def robots_txt(request):
    lines = ["User-agent: *", "Disallow: /admin/", "Disallow: /api/", "Disallow: /konto/", "Disallow: /en/account/"]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain")


@login_not_required
@require_POST
def set_language_view(request):
    """Zmiana języka z tłumaczeniem bieżącego URL-a.

    Przy ``prefix_default_language=False`` widok /i18n/setlang/ działa w języku domyślnym (PL)
    i nie rozpoznaje ścieżki /en/... — wtedy powrót na PL zostawał na stronie EN.
    Dlatego ścieżkę ``next`` rozwiązujemy w jej własnym języku.
    """
    next_path = urlsplit(request.POST.get("next") or "").path
    path_language = translation.get_language_from_path(next_path) or settings.LANGUAGE_CODE
    with translation.override(path_language):
        return set_language(request)
