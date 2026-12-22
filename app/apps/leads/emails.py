"""Treść i wysyłka maili o leadach: HTML w stylu vendeck.com i ta sama treść jako plain text.

Obie wersje powstają z jednych danych (nagłówek, wiersze, wiadomość), więc nie mogą się rozjechać.
Gwiazdki w tekstach (``*ustalić termin*``) oznaczają wyróżnienie: w HTML pogrubienie albo link, w plain text znikają.
"""

import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from urllib.parse import quote

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import escape
from django.utils.safestring import SafeString, mark_safe
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from .models import ScanLead

LOGO_PATH = Path(settings.BASE_DIR) / "theme" / "email" / "logo.png"
LOGO_CID = "logo@vendeck.com"

# Dane kontaktowe ze stopki vendeck.com
BRAND = {
    "site_url": "https://vendeck.com/",
    "phone": "+48 794 731 825",
    "company": "Aquavendo Sp. z o.o., Przemysłowa 4, 05-650 Chynów",
}

EMPHASIS_RE = re.compile(r"\*(.+?)\*")


@dataclass(frozen=True)
class Row:
    """Wiersz danych w mailu; ``display`` to wariant dla HTML (np. adres w dwóch liniach), ``url`` — link."""

    label: str
    value: str
    display: str = ""
    url: str = ""

    @property
    def html_value(self) -> str:
        return self.display or self.value


class BrandedEmail(EmailMultiAlternatives):
    """Plain text + HTML z logo osadzonym przy części HTML (cid), bez pobierania obrazka z sieci."""

    def message(self, **kwargs):
        message = super().message(**kwargs)
        html_part = message.get_body(preferencelist=("html",))
        if html_part is not None:
            html_part.add_related(
                _logo(), "image", "png", cid=f"<{LOGO_CID}>", filename="vendeck.png", disposition="inline"
            )
        return message


@cache
def _logo() -> bytes:
    return LOGO_PATH.read_bytes()


def _plain(text: str) -> str:
    return EMPHASIS_RE.sub(r"\1", text)


def _emphasized(text: str, opening: str, closing: str) -> SafeString:
    # Tekst jest escapowany przed wstawieniem znaczników
    return mark_safe(EMPHASIS_RE.sub(lambda match: f"{opening}{match[1]}{closing}", escape(text)))


def _tel_url(phone: str) -> str:
    return f"tel:{re.sub(r'[^0-9+]', '', phone)}" if phone else ""


def _mail_url(address: str, subject: str = "") -> str:
    return f"mailto:{quote(address, safe='@')}" + (f"?subject={quote(subject)}" if subject else "")


def _html_rows(lead: ScanLead, rows: list[Row]) -> dict:
    """Pierwszy wiersz (łódź, produkt, firma) jest w HTML wyeksponowany; w kontakcie najważniejsza jest wiadomość."""
    if lead.topic == ScanLead.Topic.CONTACT:
        return {"main_row": None, "table_rows": rows}
    return {"main_row": rows[0] if rows else None, "table_rows": rows[1:]}


def _address_row(label: str, lead: ScanLead, default: str = "") -> Row:
    address = lead.address_label
    display = f"{lead.street}\n{address[len(lead.street) + 2 :]}" if lead.street and address != lead.street else ""
    return Row(label, address or default, display)


def _send(*, template: str, subject: str, context: dict, to: list[str], reply_to: list[str] | None = None) -> None:
    context = {
        **context,
        "subject": subject,
        "brand": BRAND,
        "brand_phone_url": _tel_url(BRAND["phone"]),
        "logo_cid": LOGO_CID,
        "language": get_language(),
    }
    message = BrandedEmail(
        subject,
        render_to_string(f"leads/emails/{template}.txt", context),
        settings.DEFAULT_FROM_EMAIL,
        to,
        reply_to=reply_to,
    )
    message.attach_alternative(render_to_string(f"leads/emails/{template}.html", context), "text/html")
    message.send()


# --- Potwierdzenie dla klienta (w bieżącym języku) ---


def _confirmation_content(lead: ScanLead) -> dict:
    """Nagłówek, zapowiedź kolejnego kroku i dane zgłoszenia zależnie od tematu i rodzaju."""
    message = ""
    ask_for_files = False
    match (lead.topic, lead.kind):
        case (ScanLead.Topic.SHEETS, _kind):
            headline = _("dziękujemy za zapytanie o arkusze pianki.")
            next_step = _("Sprawdzimy dane i odezwiemy się *w sprawie oferty*.")
            rows = [
                Row(_("Firma"), lead.company_name),
                Row(_("Kolor arkusza"), lead.sheet_color_label or _("doradzimy")),
                Row(_("Liczba arkuszy"), str(lead.quantity or "")),
                _address_row(_("Dostawa"), lead, default=lead.country),
            ]
        case (ScanLead.Topic.CONTACT, _kind):
            headline = _("dziękujemy za wiadomość.")
            next_step = _("Przeczytamy ją i odezwiemy się *najszybciej, jak to możliwe*.")
            message = lead.notes
            rows = []
        case (ScanLead.Topic.SHIPYARD, _kind):
            headline = _("dziękujemy za zapytanie stoczni.")
            next_step = _("Sprawdzimy dane i odezwiemy się *w sprawie współpracy*.")
            rows = [
                Row(_("Firma"), lead.company_name),
                Row(_("Kraj"), lead.country),
                Row(_("Modele łodzi i ilości w roku"), lead.boat_models),
            ]
            ask_for_files = True
        case (_topic, ScanLead.Kind.ORDER):
            headline = _("dziękujemy za zamówienie produktu.")
            next_step = _("Sprawdzimy dane i odezwiemy się *w sprawie zamówienia*.")
            rows = [
                Row(_("Produkt"), lead.product_summary),
                Row(_("Ilość"), str(lead.quantity or "")),
                Row(_("Łódź"), lead.boat_label),
                _address_row(_("Adres dostawy"), lead),
            ]
        case _other:
            if lead.kind == ScanLead.Kind.QUOTE:
                headline = _("dziękujemy za zapytanie o wycenę pokładu.")
                next_step = _("Sprawdzimy dane i odezwiemy się *w sprawie wyceny*.")
            else:
                headline = _("dziękujemy za zgłoszenie skanowania łodzi.")
                next_step = _("Odezwiemy się, żeby *ustalić termin*.")
            rows = [
                Row(_("Łódź"), lead.boat_label),
                Row(_("Wybrany pokład"), lead.deck.name if lead.deck else ""),
                Row(_("Materiał pokładu"), str(lead.get_material_display()) if lead.material else ""),
                _address_row(_("Adres"), lead),
            ]
            ask_for_files = True
    rows = [row for row in [*rows, Row(_("Telefon"), lead.phone)] if row.value]
    return {
        "headline": headline,
        "next_step": _plain(next_step),
        "next_step_html": _emphasized(next_step, '<strong style="font-weight:600;">', "</strong>"),
        "rows": rows,
        **_html_rows(lead, rows),
        "message": message,
        "ask_for_files": ask_for_files,
    }


def send_confirmation(lead: ScanLead) -> None:
    """Potwierdzenie dla klienta; odpowiedzi trafiają do obsługi, nie na no-reply."""
    subject = render_to_string("leads/emails/confirmation_subject.txt", {"lead": lead}).strip()
    reply_to = settings.LEAD_REPLY_TO
    files_hint = _("*Odpowiedz na tę wiadomość* i dołącz je — projekt przygotujemy szybciej.")
    reply_url = _mail_url(reply_to[0], f"Re: {subject}")
    link = (
        f'<a href="{escape(reply_url)}" style="color:#0F3452;font-weight:600;text-decoration:underline;'
        'text-decoration-color:#5CC3F0;text-decoration-thickness:2px;text-underline-offset:4px;">'
    )
    context = {
        **_confirmation_content(lead),
        # Imię w powitaniu tylko tam, gdzie nie wymaga wołacza (EN, DE); po polsku i czesku samo „Dzień dobry,”
        "greeting_name": lead.first_name if lead.language in ("en", "de") else "",
        "files_hint": _plain(files_hint),
        "files_hint_html": _emphasized(files_hint, link, "</a>"),
        "contact_email": reply_to[0],
        "contact_email_url": _mail_url(reply_to[0]),
    }
    _send(template="confirmation_body", subject=subject, context=context, to=[lead.email], reply_to=reply_to)


# --- Powiadomienia dla zespołu (po polsku) ---


def _notification_rows(lead: ScanLead) -> list[Row]:
    """Dane leada (bez kontaktu do klienta i uwag, które mają własne miejsce w szablonie)."""
    if lead.topic == ScanLead.Topic.SHEETS:
        return [
            Row("Firma", lead.company_name),
            Row("Temat", "arkusze pianki"),
            Row("Kolor", lead.sheet_color_label or "doradźcie"),
            Row("Liczba arkuszy", str(lead.quantity or "—")),
            _address_row("Dostawa", lead, default=lead.country or "—"),
        ]
    if lead.topic == ScanLead.Topic.CONTACT:
        return [Row("Temat", "kontakt (wiadomość)")]
    if lead.topic == ScanLead.Topic.SHIPYARD:
        return [
            Row("Firma", lead.company_name),
            Row("Temat", "stocznia"),
            Row("Kraj", lead.country or "—"),
            Row("Modele i ilości w roku", lead.boat_models or "—"),
        ]
    if lead.kind == ScanLead.Kind.ORDER:
        rows = [Row("Produkt", lead.product_summary), Row("Ilość", str(lead.quantity or "—"))]
        if lead.boat_label:
            rows.append(Row("Łódź (opcjonalnie)", lead.boat_label))
        return [*rows, _address_row("Adres dostawy", lead, default="—"), Row("Zdjęcia", str(lead.photos.count()))]
    location = Row("Lokalizacja łodzi", "nie podano")
    if lead.has_location:
        source = lead.get_location_source_display()
        location = Row("Lokalizacja łodzi", f"{source} — {lead.map_url}", source, lead.map_url)
    rows = [Row("Łódź", lead.boat_label or "—")]
    if lead.deck:
        rows.append(Row("Pokład", lead.deck.name_pl))
    return [
        *rows,
        Row("Materiał", str(lead.get_material_display() or "bez preferencji")),
        _address_row("Adres", lead, default="nie podano"),
        location,
        Row("Zdjęcia", str(lead.photos.count())),
    ]


def send_notification(lead: ScanLead) -> None:
    """Powiadomienie zespołu o nowym leadzie."""
    subject = render_to_string("leads/emails/notify_subject.txt", {"lead": lead}).strip()
    rows = _notification_rows(lead)
    context = {
        "lead": lead,
        "email_url": _mail_url(lead.email) if lead.email else "",
        "phone_url": _tel_url(lead.phone),
        "rows": rows,
        **_html_rows(lead, rows),
        "message_label": "Wiadomość" if lead.topic == ScanLead.Topic.CONTACT else "Uwagi",
        "message": lead.notes,
    }
    _send(template="notify_body", subject=subject, context=context, to=settings.LEAD_NOTIFY_EMAILS)


def send_limit_alert(limit: int) -> None:
    """Powiadomienie zespołu o przekroczonym globalnym limicie zgłoszeń."""
    _send(
        template="limit_alert",
        subject="Formularz leadów: przekroczony limit zgłoszeń",
        context={"limit": limit},
        to=settings.LEAD_NOTIFY_EMAILS,
    )
