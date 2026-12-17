"""Produkty do zamówienia przez formularz na vendeck.com (rodzaj leada „zamówienie produktu”).

Lista statyczna, jak materiały: nazwy w tłumaczeniach, slug trafia do pola ``ScanLead.product``.
Cen nie podajemy — zamówienie obsługuje zespół (kontakt po otrzymaniu zgłoszenia).
"""

from dataclasses import dataclass

from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _


@dataclass(frozen=True)
class LeadProduct:
    slug: str
    name: str | Promise
    # Folia na szablony: klient może podać model łodzi, do której jej potrzebuje (opcjonalnie)
    asks_boat: bool = False


LEAD_PRODUCTS: tuple[LeadProduct, ...] = (
    LeadProduct(slug="template-foil", name=_("Folia na szablony"), asks_boat=True),
    LeadProduct(slug="primer-3m", name="3M Primer 94"),
    LeadProduct(slug="solve", name="VENDECK SOLVE"),
    LeadProduct(slug="flat-fenders", name=_("Odbijacze VENDECK FLAT FENDERS")),
)

PRODUCT_CHOICES: list[tuple[str, str | Promise]] = [(product.slug, product.name) for product in LEAD_PRODUCTS]
PRODUCTS_WITH_BOAT = frozenset(product.slug for product in LEAD_PRODUCTS if product.asks_boat)


# Produkty „historyczne” (lista powyżej): serwer zna ich nazwę i flagę łodzi. Inne slugi (T090) pochodzą ze strony.
LEGACY_PRODUCT_SLUGS = frozenset(product.slug for product in LEAD_PRODUCTS)
PRODUCT_SLUG_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
PRODUCT_SLUG_MAX_LENGTH = 40


def legacy_product_name(slug: str, *, lang: str | None = None) -> str:
    """Nazwa produktu historycznego: w języku ``lang`` (domyślnie PL, dla zespołu), w bieżącym przy ``lang=""``."""
    from django.utils.translation import override

    for product in LEAD_PRODUCTS:
        if product.slug != slug:
            continue
        if lang == "":
            return str(product.name)
        with override(lang or "pl"):
            return str(product.name)
    return ""
