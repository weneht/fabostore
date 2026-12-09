from django.utils.translation import get_language

from theme.vendeck_brand import CONTACT_URLS

from .services import is_scan_available


def scan(request):
    """Czy pokazywać wejścia do skanowania (tylko PL) i dokąd kierować zamiast nich (kontakt na vendeck.com)."""
    language = (get_language() or "pl").split("-")[0]
    return {
        "scan_available": is_scan_available(language),
        "vendeck_contact_url": CONTACT_URLS.get(language, CONTACT_URLS["pl"]),
    }
