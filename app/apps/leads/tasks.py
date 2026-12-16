import logging

from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMessage, send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone, translation

from common.images import normalize_image

from .models import ScanLead

logger = logging.getLogger("apps.leads")


@shared_task(autoretry_for=(OSError,), retry_backoff=True, max_retries=3)
@transaction.atomic
def process_lead_photos(lead_id: int) -> int:
    """Zdjęcia leada → JPEG bez EXIF/GPS, obrócone i zmniejszone; potem lead staje się widoczny w API.

    Blokada wiersza leada: ack/usunięcie czeka na koniec obróbki (bez osieroconych plików).
    """
    lead = ScanLead.objects.select_for_update().filter(pk=lead_id).first()
    if lead is None:
        return 0
    processed = 0
    for photo in lead.photos.all():
        old_name = photo.image.name
        with photo.image.open("rb") as source:
            content = normalize_image(source)
        photo.image.save(old_name.rsplit("/", 1)[-1], content, save=False)
        photo.save(update_fields=["image", "modified_at"])
        if photo.image.name != old_name:
            photo.image.storage.delete(old_name)
        processed += 1
    lead.photos_ready_at = timezone.now()
    lead.save(update_fields=["photos_ready_at", "modified_at"])
    return processed


@shared_task(autoretry_for=(OSError,), retry_backoff=True, max_retries=5)
def send_lead_emails(lead_id: int) -> None:
    """Potwierdzenie dla klienta (w jego języku, gdy podał e-mail) i powiadomienie dla zespołu."""
    lead = ScanLead.objects.filter(pk=lead_id).select_related("boat_model__brand", "deck").first()
    if lead is None:
        return
    context = {"lead": lead, "site_url": settings.SITE_URL}
    if lead.email:
        # Imię w powitaniu tylko tam, gdzie nie wymaga wołacza (EN, DE); po polsku i czesku samo „Dzień dobry,”
        context["greeting_name"] = lead.first_name if lead.language in ("en", "de") else ""
        with translation.override(lead.language):
            subject = render_to_string("leads/emails/confirmation_subject.txt", context).strip()
            body = render_to_string("leads/emails/confirmation_body.txt", context)
        # Mail prosi o odpowiedź przy zmianie danych — odpowiedzi trafiają do obsługi, nie na no-reply
        EmailMessage(subject, body, settings.DEFAULT_FROM_EMAIL, [lead.email], reply_to=settings.LEAD_REPLY_TO).send()

    if settings.LEAD_NOTIFY_EMAILS:
        with translation.override("pl"):
            subject = render_to_string("leads/emails/notify_subject.txt", context).strip()
            body = render_to_string("leads/emails/notify_body.txt", context)
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, settings.LEAD_NOTIFY_EMAILS)


@shared_task
def purge_expired_leads_task() -> int:
    """Codziennie (Celery Beat): usuwa leady niepobrane przez fabo po okresie przechowywania."""
    from .services import purge_expired_leads

    return purge_expired_leads()


@shared_task(autoretry_for=(OSError,), retry_backoff=True, max_retries=5)
def send_global_limit_alert(limit: int) -> None:
    """Powiadomienie zespołu: przekroczony globalny limit zgłoszeń (możliwy atak spamowy)."""
    if not settings.LEAD_NOTIFY_EMAILS:
        return
    send_mail(
        "Formularz leadów: przekroczony limit zgłoszeń",
        f"W bieżącej godzinie przyszło ponad {limit} zgłoszeń. Kolejne są odrzucane (429) do końca godziny.\n"
        "Sprawdź leady w adminie fabostore — możliwy spam. Limit: LEAD_GLOBAL_LIMIT_PER_HOUR.",
        settings.DEFAULT_FROM_EMAIL,
        settings.LEAD_NOTIFY_EMAILS,
    )
