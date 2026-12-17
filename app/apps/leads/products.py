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
