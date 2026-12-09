from django.conf import settings
from django.contrib.auth.decorators import login_not_required, permission_required
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods

from apps.catalog.materials import LEAD_MATERIALS, MATERIAL_CHOICES
from apps.catalog.models import BoatModel, Deck
from apps.users.services import get_client_ip, get_user_agent
from common.media import serve_private_file

from .forms import ScanLeadForm
from .models import ScanLead, ScanLeadPhoto
from .services import create_lead, is_rate_limited, register_submission

THANK_YOU_SESSION_KEY = "lead_submitted"
LEAD_MODES = ("scan", "quote")


def _initial_from_query(request) -> dict:
    """Wstępny wybór łodzi/pokładu/materiału z linków „Zamów skanowanie” i „Zapytaj o wycenę”."""
    initial = {}
    material = request.GET.get("material")
    if material in dict(MATERIAL_CHOICES):
        initial["material"] = material
    deck_id = request.GET.get("deck")
    model_id = request.GET.get("model")
    if deck_id and deck_id.isdigit():
        deck = Deck.objects.published().select_related("boat_model").filter(pk=deck_id).first()
        if deck:
            initial.update({"deck": deck.pk, "boat_model": deck.boat_model_id})
    elif model_id and model_id.isdigit():
        if BoatModel.objects.published().filter(pk=model_id).exists():
            initial["boat_model"] = int(model_id)
    return initial


@login_not_required
@require_http_methods(["GET", "POST"])
def lead_create(request, mode="scan"):
    """Formularz leada we wszystkich językach. ``mode`` zmienia tylko nagłówek — rodzaj leada wynika z wypełnienia.

    Wejścia „Zamów skanowanie” pokazujemy tylko w PL (skanowania poza Polską nie komunikujemy aktywnie).
    """
    mode = mode if mode in LEAD_MODES else "scan"
    if request.method == "POST":
        form = ScanLeadForm(request.POST, request.FILES)
        ip_address = get_client_ip(request)
        if form.is_spam:
            # Bot — udajemy sukces, nic nie zapisujemy
            kind = ScanLead.Kind.QUOTE if mode == "quote" else ScanLead.Kind.SCAN
            request.session[THANK_YOU_SESSION_KEY] = {"kind": kind, "email": bool(form.data.get("email"))}
            return redirect("leads:thanks")
        if is_rate_limited(ip_address=ip_address):
            form.add_error(None, _("Dostaliśmy zbyt wiele zgłoszeń z tego urządzenia. Spróbuj ponownie za chwilę."))
        elif form.is_valid():
            lead = create_lead(
                form=form,
                photos=form.cleaned_data.get("photos") or [],
                ip_address=ip_address,
                user_agent=get_user_agent(request),
            )
            register_submission(ip_address=ip_address)
            request.session[THANK_YOU_SESSION_KEY] = {"kind": lead.kind, "email": bool(lead.email)}
            return redirect("leads:thanks")
        status = 400
    else:
        form = ScanLeadForm(initial=_initial_from_query(request))
        status = 200

    context = {
        "form": form,
        "mode": mode,
        "map_config": _map_config(form),
        "photo_config": _photo_config(),
        "lead_form_config": _lead_form_config(form, mode),
        "material_options": LEAD_MATERIALS,
        "material_value": form["material"].value() or "",
    }
    selected_deck = None
    deck_value = form["deck"].value()
    if deck_value and str(deck_value).isdigit():
        selected_deck = Deck.objects.published().select_related("boat_model__brand").filter(pk=deck_value).first()
    context["selected_deck"] = selected_deck
    return render(request, "leads/lead_form.html", context, status=status)


def _lead_form_config(form, mode: str) -> dict:
    """Konfiguracja komponentu Alpine ``leadForm`` (podsumowanie na żywo, karta skanowania)."""
    address_fields = ("street", "postal_code", "city", "latitude")
    scan_open = (
        mode == "scan"
        or any(form[name].value() for name in address_fields)
        or any(name in form.errors for name in address_fields)
    )
    return {
        "scanOpen": scan_open,
        "hasPin": bool(form["latitude"].value()),
        "manual": not form["boat_model"].value(),
        "materialPicked": bool(form["material"].value()),
        "materials": {slug: str(name) for slug, name in MATERIAL_CHOICES},
        "labels": {
            "advise": _("Doradźcie mi"),
            "quote": _("Wycena"),
            "scan": _("Wycena + skanowanie na miejscu"),
            "submitQuote": _("Wyślij zapytanie"),
            "submitScan": _("Zamów skanowanie"),
        },
    }


def _photo_config() -> dict:
    """Konfiguracja strefy zdjęć (Alpine photoDrop)."""
    max_photos = settings.LEAD_MAX_PHOTOS
    return {
        "max": max_photos,
        "messages": {
            "tooMany": _("Możesz dodać maksymalnie %(count)s zdjęć.") % {"count": max_photos},
            "notImage": _("Pominęliśmy pliki, które nie są zdjęciami."),
            # Placeholdery podmienia JS
            "count": _("Dodano zdjęć: %(count)s z %(max)s"),
        },
    }


def _map_config(form) -> dict:
    """Konfiguracja mapy dla komponentu Alpine ``locationPicker`` (json_script)."""

    def _float(name):
        value = form[name].value()
        try:
            return float(value) if value not in (None, "") else None
        except (TypeError, ValueError):
            return None

    return {
        "tileUrl": settings.MAP_TILE_URL,
        "attribution": settings.MAP_TILE_ATTRIBUTION,
        "center": list(settings.MAP_DEFAULT_CENTER),
        "zoom": settings.MAP_DEFAULT_ZOOM,
        "lat": _float("latitude"),
        "lng": _float("longitude"),
        "source": form["location_source"].value() or "none",
        "accuracy": _float("location_accuracy_m"),
        "icons": {
            "icon": static("vendor/leaflet/images/marker-icon.png"),
            "icon2x": static("vendor/leaflet/images/marker-icon-2x.png"),
            "shadow": static("vendor/leaflet/images/marker-shadow.png"),
        },
        "messages": {
            "hint": _("Dotknij mapy albo użyj lokalizacji telefonu, jeśli jesteś przy łodzi."),
            "pin": _("Pinezka ustawiona. Możesz ją przesunąć."),
            "gps": _("Lokalizacja z telefonu (dokładność ok. %(m)s m). Możesz przesunąć pinezkę."),
            "denied": _("Brak zgody na lokalizację. Zaznacz miejsce ręcznie na mapie."),
            "failed": _("Nie udało się ustalić lokalizacji. Zaznacz miejsce ręcznie na mapie."),
            "unsupported": _("Ta przeglądarka nie udostępnia lokalizacji. Zaznacz miejsce ręcznie na mapie."),
        },
    }


@login_not_required
def lead_thanks(request):
    submitted = request.session.pop(THANK_YOU_SESSION_KEY, None)
    if not isinstance(submitted, dict):
        return redirect("leads:create")
    return render(request, "leads/thanks.html", {"kind": submitted.get("kind"), "has_email": submitted.get("email")})


@permission_required("leads.view_scanlead", raise_exception=True)
def lead_photo(request, photo_id):
    """Podgląd zdjęcia leada dla administracji (pliki prywatne)."""
    photo = get_object_or_404(ScanLeadPhoto, pk=photo_id)
    return serve_private_file(photo.image)
