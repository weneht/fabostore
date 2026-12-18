"""Leady z formularza publicznego: skanowanie łodzi, zapytanie o wycenę albo zamówienie produktu.

Rodzaj skanowanie/wycena wynika z wypełnienia (adres lub pinezka), zamówienie — z pola ``product``.

Fabo pobiera je przez API; potwierdzone pobranie usuwa lead.
"""

import uuid

from django.conf import settings
from django.db import models

from apps.catalog.materials import MATERIAL_CHOICES
from common.models import TimeStampedModel
from common.storage import private_storage

from .products import PRODUCT_SLUG_MAX_LENGTH, legacy_product_name

# Wartość pola sheet_color: klient prosi o doradzenie koloru
SHEET_COLOR_ADVISE = "advise"


class ScanLead(TimeStampedModel):
    class Kind(models.TextChoices):
        # Ustawia serwis: adres lub pinezka → skanowanie, inaczej → wycena
        SCAN = "scan", "Skanowanie"
        QUOTE = "quote", "Wycena"
        # Zamówienie produktu pomocniczego (folia, primer…) — bez łodzi i skanowania
        ORDER = "order", "Zamówienie produktu"

    class Topic(models.TextChoices):
        # Temat zapytania: czego dotyczy zgłoszenie (kind mówi, na jakim jest etapie)
        GENERAL = "general", "Ogólne (wycena, skanowanie, zamówienie)"
        SHEETS = "sheets", "Arkusze pianki"
        SHIPYARD = "shipyard", "Stocznia"
        CONTACT = "contact", "Kontakt (wiadomość)"

    class LocationSource(models.TextChoices):
        NONE = "none", "Brak"
        GPS = "gps", "GPS telefonu"
        PIN = "pin", "Pinezka na mapie"

    class Status(models.TextChoices):
        NEW = "new", "Nowy"
        REJECTED = "rejected", "Odrzucony"

    public_id = models.UUIDField("Identyfikator", default=uuid.uuid4, unique=True, editable=False)
    kind = models.CharField("Rodzaj", max_length=8, choices=Kind.choices, default=Kind.SCAN, db_index=True)

    topic = models.CharField("Temat", max_length=16, choices=Topic.choices, default=Topic.GENERAL, db_index=True)

    # Formularz ma jedno pole „Imię i nazwisko” (podział po pierwszej spacji) i wymaga e-maila LUB telefonu
    first_name = models.CharField("Imię", max_length=80)
    last_name = models.CharField("Nazwisko", max_length=120, blank=True)
    email = models.EmailField("E-mail", blank=True)
    phone = models.CharField("Telefon", max_length=32, blank=True)

    # Adres opcjonalny — potrzebny tylko do skanowania
    street = models.CharField("Ulica i numer", max_length=200, blank=True)
    postal_code = models.CharField("Kod pocztowy", max_length=16, blank=True)
    city = models.CharField("Miejscowość", max_length=120, blank=True)
    country = models.CharField("Kraj", max_length=80, blank=True)

    # Dokładne miejsce łodzi (pinezka / GPS telefonu) — do planowania tras w fabo
    latitude = models.DecimalField("Szerokość geogr.", max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField("Długość geogr.", max_digits=9, decimal_places=6, null=True, blank=True)
    location_source = models.CharField(
        "Źródło lokalizacji", max_length=16, choices=LocationSource.choices, default=LocationSource.NONE
    )
    location_accuracy_m = models.PositiveIntegerField("Dokładność GPS (m)", null=True, blank=True)

    boat_brand_name = models.CharField("Marka łodzi", max_length=120, blank=True)
    boat_model_name = models.CharField("Model łodzi", max_length=160, blank=True)
    boat_model = models.ForeignKey(
        "catalog.BoatModel",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="leads",
        verbose_name="Model łodzi z katalogu",
    )
    deck = models.ForeignKey(
        "catalog.Deck",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="leads",
        verbose_name="Wybrany pokład",
    )
    material = models.CharField("Preferowany materiał", max_length=16, choices=MATERIAL_CHOICES, blank=True)
    notes = models.TextField("Uwagi", blank=True)

    # Temat „arkusze” i „stocznia”: firma; kolor arkusza (np. 52/01 albo „advise”); modele i ilości w roku
    company_name = models.CharField("Firma", max_length=120, blank=True)
    sheet_color = models.CharField("Kolor arkusza", max_length=80, blank=True)
    boat_models = models.TextField("Modele łodzi i ilości w roku", max_length=2000, blank=True)

    # Zamówienie produktu (kind=order) albo liczba arkuszy (topic=sheets)
    # Slug z products.yaml strony (T090) albo historyczny; nazwa PL i wariant przychodzą z zamówienia
    product = models.CharField("Produkt", max_length=PRODUCT_SLUG_MAX_LENGTH, blank=True)
    product_name = models.CharField("Nazwa produktu", max_length=120, blank=True)
    product_variant = models.CharField("Wariant produktu", max_length=120, blank=True)
    quantity = models.PositiveSmallIntegerField("Ilość", null=True, blank=True)

    language = models.CharField("Język", max_length=8, choices=settings.LANGUAGES, default="pl")
    consent_rodo = models.BooleanField("Zgoda na przetwarzanie danych", default=False)
    consent_at = models.DateTimeField("Data zgody", null=True, blank=True)

    status = models.CharField("Status", max_length=16, choices=Status.choices, default=Status.NEW, db_index=True)
    # Ustawiane po obróbce zdjęć (EXIF/GPS usunięte) — dopiero wtedy lead jest widoczny w API dla fabo
    photos_ready_at = models.DateTimeField("Zdjęcia przetworzone", null=True, blank=True, db_index=True)

    source_ip = models.GenericIPAddressField("IP", null=True, blank=True)
    user_agent = models.CharField("User agent", max_length=512, blank=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Lead"
        verbose_name_plural = "Leady"

    def __str__(self):
        return f"{self.full_name} — {self.boat_label or 'łódź?'} ({self.created_at:%Y-%m-%d})"

    @property
    def full_name(self) -> str:
        return " ".join(part for part in (self.first_name, self.last_name) if part)

    @property
    def has_address(self) -> bool:
        return bool(self.street or self.postal_code or self.city)

    @property
    def address_label(self) -> str:
        if not self.has_address:
            return ""
        locality = " ".join(part for part in (self.postal_code, self.city) if part)
        return ", ".join(part for part in (self.street, locality, self.country) if part)

    @property
    def has_location(self) -> bool:
        return self.latitude is not None and self.longitude is not None

    @property
    def map_url(self) -> str:
        """Link do OpenStreetMap z pinezką."""
        if not self.has_location:
            return ""
        return (
            f"https://www.openstreetmap.org/?mlat={self.latitude}&mlon={self.longitude}"
            f"#map=17/{self.latitude}/{self.longitude}"
        )

    @property
    def is_topic_request(self) -> bool:
        """Zapytanie tematyczne (arkusze, stocznia): adres to dostawa, bez łodzi."""
        return self.topic != self.Topic.GENERAL

    @property
    def sheet_color_label(self) -> str:
        return "" if self.sheet_color == SHEET_COLOR_ADVISE else self.sheet_color

    @property
    def product_name_pl(self) -> str:
        """Nazwa produktu po polsku (dla zespołu i fabo): z zamówienia, dla historycznych z listy, inaczej slug."""
        if not self.product:
            return ""
        return self.product_name or legacy_product_name(self.product) or self.product

    @property
    def product_label(self) -> str:
        """Nazwa do maili w bieżącym języku: historyczne tłumaczone, produkty ze strony — nazwa z zamówienia."""
        if not self.product:
            return ""
        return legacy_product_name(self.product, lang="") or self.product_name or self.product

    @property
    def product_summary(self) -> str:
        """Produkt z wariantem, np. „Miarka na ryby — 50 cm”."""
        label = self.product_label
        return f"{label} — {self.product_variant}" if label and self.product_variant else label

    @property
    def boat_label(self) -> str:
        if self.boat_model_id:
            return str(self.boat_model)
        return " ".join(part for part in (self.boat_brand_name, self.boat_model_name) if part)


def lead_photo_upload_to(instance, filename):
    return f"leads/{instance.lead.public_id}/{uuid.uuid4().hex}.jpg"


class ScanLeadPhoto(TimeStampedModel):
    lead = models.ForeignKey(ScanLead, on_delete=models.CASCADE, related_name="photos", verbose_name="Lead")
    image = models.ImageField("Zdjęcie", upload_to=lead_photo_upload_to, storage=private_storage)
    original_name = models.CharField("Nazwa oryginalna", max_length=255, blank=True)

    class Meta:
        ordering = ("pk",)
        verbose_name = "Zdjęcie leada"
        verbose_name_plural = "Zdjęcia leadów"

    def __str__(self):
        return self.original_name or self.image.name


class DeletedLead(models.Model):
    """Ślad po usuniętym leadzie (bez danych osobowych) — ponowne ack/DELETE z fabo są idempotentne."""

    class Reason(models.TextChoices):
        ACKNOWLEDGED = "acknowledged", "Pobrany przez fabo"
        REQUEST = "request", "Żądanie usunięcia"
        RETENTION = "retention", "Upływ okresu przechowywania"

    public_id = models.UUIDField("Identyfikator leada", unique=True)
    reason = models.CharField("Powód", max_length=16, choices=Reason.choices)
    deleted_at = models.DateTimeField("Usunięto", auto_now_add=True)

    class Meta:
        ordering = ("-deleted_at",)
        verbose_name = "Usunięty lead"
        verbose_name_plural = "Usunięte leady"

    def __str__(self):
        return f"{self.public_id} ({self.get_reason_display()})"
