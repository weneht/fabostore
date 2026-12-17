"""Leady: zapis z formularza, antyspam, ack fabo (= usunięcie), retencja, usuwanie na żądanie."""

from __future__ import annotations

import logging
import time
from datetime import timedelta

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from django.utils.translation import get_language

from .models import DeletedLead, ScanLead, ScanLeadPhoto
from .products import LEGACY_PRODUCT_SLUGS

logger = logging.getLogger("apps.leads")

_RATE_KEY = "leads:rate:{ip}"
_GLOBAL_KEY = "leads:global:{hour}"
_GLOBAL_ALERT_KEY = "leads:global-alert:{hour}"
_FORM_TOKEN_SALT = "leads.public-form"


def is_scan_available(language: str | None = None) -> bool:
    """Czy w danym języku oferujemy skanowanie — tylko PL (usługa dostępna w Polsce)."""
    return (language or get_language() or settings.LANGUAGE_CODE).split("-")[0] in settings.SCAN_LANGUAGES


def is_rate_limited(*, ip_address: str) -> bool:
    """Czy IP przekroczyło limit zgłoszeń w oknie czasowym."""
    return cache.get(_RATE_KEY.format(ip=ip_address), 0) >= settings.LEAD_RATE_LIMIT_COUNT


def _increment(key: str, *, timeout: int) -> None:
    if cache.add(key, 1, timeout=timeout):
        return
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=timeout)


def _hour_bucket() -> str:
    return timezone.now().strftime("%Y%m%d%H")


def register_submission(*, ip_address: str) -> None:
    """Liczy zgłoszenie do limitu z IP i do limitu globalnego (bieżąca godzina)."""
    _increment(_RATE_KEY.format(ip=ip_address), timeout=settings.LEAD_RATE_LIMIT_WINDOW_SECONDS)
    _increment(_GLOBAL_KEY.format(hour=_hour_bucket()), timeout=2 * 3600)


def is_globally_limited() -> bool:
    """Bezpiecznik przy zalewie zgłoszeń: limit wszystkich zgłoszeń w bieżącej godzinie."""
    return cache.get(_GLOBAL_KEY.format(hour=_hour_bucket()), 0) >= settings.LEAD_GLOBAL_LIMIT_PER_HOUR


def notify_global_limit() -> None:
    """E-mail do zespołu o przekroczeniu limitu globalnego — raz na godzinę."""
    from .tasks import send_global_limit_alert

    hour = _hour_bucket()
    if cache.add(_GLOBAL_ALERT_KEY.format(hour=hour), 1, timeout=2 * 3600):
        logger.warning("Przekroczony globalny limit leadów (%s/h)", settings.LEAD_GLOBAL_LIMIT_PER_HOUR)
        send_global_limit_alert.delay(settings.LEAD_GLOBAL_LIMIT_PER_HOUR)


class FormTokenInvalid(Exception):
    """Brak, podrobiony albo przeterminowany token formularza."""


def make_form_token(*, issued_at: float | None = None) -> str:
    """Podpisany znacznik czasu wydania formularza (publiczne API leadów)."""
    return signing.dumps({"t": int(issued_at if issued_at is not None else time.time())}, salt=_FORM_TOKEN_SALT)


def form_token_age(token: str | None) -> float:
    """Wiek tokenu w sekundach. Rzuca ``FormTokenInvalid`` dla złego lub starszego niż limit."""
    if not token:
        raise FormTokenInvalid
    try:
        age = time.time() - float(signing.loads(token, salt=_FORM_TOKEN_SALT)["t"])
    except (signing.BadSignature, KeyError, TypeError, ValueError) as exc:
        raise FormTokenInvalid from exc
    if age > settings.LEAD_FORM_TOKEN_MAX_AGE_SECONDS:
        raise FormTokenInvalid
    return age


def detect_kind(*, lead: ScanLead) -> str:
    """Rodzaj zgłoszenia: produkt → zamówienie; adres lub pinezka → skanowanie, inaczej → wycena."""
    if lead.product:
        return ScanLead.Kind.ORDER
    if lead.is_topic_request:
        # Adres w arkuszach to dostawa, nie miejsce skanowania
        return ScanLead.Kind.QUOTE
    return ScanLead.Kind.SCAN if lead.has_address or lead.has_location else ScanLead.Kind.QUOTE


def topic_summary(*, lead: ScanLead) -> str:
    """Czytelne podsumowanie zapytania tematycznego do ``notes`` — dla fabo bez obsługi nowych pól.

    Po polsku (czyta zespół); pusty dla tematu ogólnego.
    """
    if lead.topic == ScanLead.Topic.SHEETS:
        color = lead.sheet_color_label or "doradźcie"
        delivery = ", ".join(part for part in (lead.postal_code, lead.city, lead.country) if part)
        return (
            f"[Arkusze] firma: {lead.company_name}; kolor: {color}; "
            f"liczba arkuszy: {lead.quantity}; dostawa: {delivery}"
        )
    if lead.topic == ScanLead.Topic.SHIPYARD:
        return (
            f"[Stocznia] firma: {lead.company_name}; kraj: {lead.country}; modele i ilości w roku: {lead.boat_models}"
        )
    if lead.product and lead.product not in LEGACY_PRODUCT_SLUGS:
        return f"[Produkt] {lead.product_summary}"
    return ""


@transaction.atomic
def create_lead(*, form, photos, ip_address: str | None, user_agent: str = "") -> ScanLead:
    """Zapisuje lead z formularza i jego zdjęcia; przetwarzanie zdjęć i e-maile po commicie (Celery)."""
    from .tasks import process_lead_photos, send_lead_emails

    lead = form.save(commit=False)
    lead.kind = detect_kind(lead=lead)
    if lead.boat_model_id:
        lead.boat_brand_name = lead.boat_brand_name or lead.boat_model.brand.name
        lead.boat_model_name = lead.boat_model_name or lead.boat_model.name
    summary = topic_summary(lead=lead)
    if summary:
        lead.notes = f"{lead.notes}\n\n{summary}" if lead.notes else summary
    lead.language = (get_language() or settings.LANGUAGE_CODE)[:2]
    lead.consent_at = timezone.now()
    lead.source_ip = ip_address or None
    lead.user_agent = (user_agent or "")[:512]
    lead.save()

    for uploaded in photos:
        photo = ScanLeadPhoto(lead=lead, original_name=uploaded.name[:255])
        photo.image.save(uploaded.name, uploaded, save=False)
        photo.save()

    lead_id = lead.pk
    transaction.on_commit(lambda: process_lead_photos.delay(lead_id))
    transaction.on_commit(lambda: send_lead_emails.delay(lead_id))
    logger.info("Nowy lead public_id=%s kind=%s photos=%s", lead.public_id, lead.kind, len(photos))
    return lead


class LeadNotFound(Exception):
    """Leada nie ma i nigdy nie było (brak śladu usunięcia)."""


class LeadNotReady(Exception):
    """Zdjęcia leada jeszcze w obróbce — lead niewidoczny dla fabo."""


class LeadPhotosMismatch(Exception):
    """fabo potwierdziło inny zestaw zdjęć niż ma lead — nic nie usuwamy."""

    def __init__(self, *, expected: set[int], received: set[int]):
        self.missing = sorted(expected - received)
        self.unexpected = sorted(received - expected)
        super().__init__(f"Brakujące zdjęcia: {self.missing}, nieznane: {self.unexpected}")


def was_deleted(*, public_id) -> bool:
    return DeletedLead.objects.filter(public_id=public_id).exists()


@transaction.atomic
def acknowledge_lead(*, public_id, photo_ids: list[int]) -> bool:
    """Potwierdzenie pobrania przez fabo = usunięcie leada i zdjęć z fabostore.

    Zwraca True, gdy usunięto teraz, False, gdy lead był już wcześniej usunięty (ponowne ack).
    """
    lead = ScanLead.objects.select_for_update().filter(public_id=public_id, photos_ready_at__isnull=False).first()
    if lead is None:
        if ScanLead.objects.filter(public_id=public_id).exists():
            raise LeadNotReady(public_id)
        if was_deleted(public_id=public_id):
            return False
        raise LeadNotFound(public_id)
    expected = set(lead.photos.values_list("pk", flat=True))
    received = set(photo_ids)
    if expected != received:
        raise LeadPhotosMismatch(expected=expected, received=received)
    delete_lead(lead=lead, reason=DeletedLead.Reason.ACKNOWLEDGED)
    return True


@transaction.atomic
def delete_lead(*, lead: ScanLead, reason: str = DeletedLead.Reason.REQUEST) -> None:
    """Usuwa lead i jego zdjęcia, zostawia ślad bez danych osobowych."""
    public_id = lead.public_id
    # Czekamy na ewentualną obróbkę zdjęć (task trzyma blokadę) — potem czytamy aktualne nazwy plików
    ScanLead.objects.select_for_update().filter(pk=lead.pk).exists()
    files = [photo.image for photo in ScanLeadPhoto.objects.filter(lead_id=lead.pk) if photo.image]
    lead.delete()
    DeletedLead.objects.get_or_create(public_id=public_id, defaults={"reason": reason})

    def _remove_files():
        for field_file in files:
            try:
                field_file.storage.delete(field_file.name)
            except OSError:
                logger.warning("Nie udało się usunąć pliku %s", field_file.name)

    transaction.on_commit(_remove_files)
    logger.info("Usunięto lead public_id=%s (powód: %s)", public_id, reason)


def purge_expired_leads(*, now=None) -> int:
    """Usuwa leady niepobrane przez fabo dłużej niż okres przechowywania (od daty zgłoszenia)."""
    now = now or timezone.now()
    cutoff = now - timedelta(days=365 * settings.PRIVACY_LEAD_RETENTION_YEARS)
    count = 0
    for lead in ScanLead.objects.filter(created_at__lt=cutoff).prefetch_related("photos"):
        delete_lead(lead=lead, reason=DeletedLead.Reason.RETENTION)
        count += 1
    if count:
        logger.info("Retencja: usunięto %s przeterminowanych leadów", count)
    return count
