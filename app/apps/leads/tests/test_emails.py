"""Maile o leadach: wersja HTML z logo i plain text o tej samej treści."""

import pytest
from django.core import mail
from django.utils import translation

from apps.leads.emails import LOGO_CID, send_confirmation, send_notification
from apps.leads.models import ScanLead
from apps.leads.tasks import send_global_limit_alert, send_lead_emails

pytestmark = pytest.mark.django_db

ORDER = {"kind": "order", "product": "fish-ruler", "product_name": "Miarka na ryby", "quantity": 2}
SHEETS = {
    "kind": "quote",
    "topic": "sheets",
    "company_name": "Stocznia Test",
    "sheet_color": "advise",
    "quantity": 4,
}
SHIPYARD = {"kind": "quote", "topic": "shipyard", "company_name": "Stocznia Test", "boat_models": "A 20\nB 30"}
CONTACT = {"kind": "quote", "topic": "contact", "notes": "Pierwsza linia\nDruga linia"}
BOAT = {"boat_brand_name": "Bayliner", "boat_model_name": "742", "material": "esthec"}
VARIANTS = {
    "scan": {"kind": "scan", **BOAT},
    "quote": {"kind": "quote", **BOAT},
    "order": ORDER,
    "sheets": SHEETS,
    "shipyard": SHIPYARD,
    "contact": CONTACT,
}


def _lead(**extra) -> ScanLead:
    data = {
        "first_name": "Anna",
        "last_name": "Nowak",
        "email": "anna@example.com",
        "phone": "+48 600 700 800",
        "street": "Morska 5",
        "postal_code": "81-001",
        "city": "Gdynia",
        "country": "Polska",
        "language": "pl",
    }
    return ScanLead.objects.create(**{**data, **extra})


def _html(message) -> str:
    (alternative,) = message.alternatives
    assert alternative.mimetype == "text/html"
    return alternative.content


@pytest.mark.parametrize("variant", VARIANTS)
@pytest.mark.parametrize("lang", ["pl", "en", "de", "cs"])
def test_every_mail_has_html_and_plain_text(settings, variant, lang):
    settings.LEAD_NOTIFY_EMAILS = ["biuro@example.com"]
    send_lead_emails(_lead(language=lang, **VARIANTS[variant]).pk)
    client_mail, team_mail = mail.outbox
    for message in (client_mail, team_mail):
        html = _html(message)
        assert "+48 600 700 800" in message.body and "+48 600 700 800" in html
        # Znaczniki wyróżnienia i niewyrenderowany szablon nie trafiają do klienta
        for content in (message.body, html):
            assert "*" not in content and "{{" not in content and "{%" not in content
    assert f'<html lang="{lang}">' in _html(client_mail) and '<html lang="pl">' in _html(team_mail)


@pytest.mark.parametrize(
    ("lang", "headline", "emphasis"),
    [
        ("pl", "Dziękujemy za zgłoszenie skanowania łodzi.", "ustalić termin"),
        ("en", "Thank you for requesting a boat scan.", "to arrange a date"),
        ("de", "Vielen Dank für Ihre Anfrage zum Scannen Ihres Bootes.", "einen Termin zu vereinbaren"),
        ("cs", "Děkujeme za žádost o skenování lodi.", "domluvíme termín"),
    ],
)
def test_scan_confirmation_headline_and_emphasis(lang, headline, emphasis):
    with translation.override(lang):
        send_confirmation(_lead(language=lang, **VARIANTS["scan"]))
    html = _html(mail.outbox[0])
    assert headline in html
    assert f'<strong style="font-weight:600;">{emphasis}</strong>' in html
    assert emphasis in mail.outbox[0].body


def test_mime_structure_keeps_plain_text_first_and_logo_inside_html():
    """Program bez HTML pokaże plain text; logo jest przy HTML (related), nie jako osobny załącznik."""
    with translation.override("pl"):
        send_confirmation(_lead(**VARIANTS["scan"]))
    message = mail.outbox[0].message()
    assert message.get_content_type() == "multipart/alternative"
    plain, related = message.iter_parts()
    assert plain.get_content_type() == "text/plain" and related.get_content_type() == "multipart/related"
    html, logo = related.iter_parts()
    assert f"cid:{LOGO_CID}" in html.get_content()
    assert logo["Content-ID"] == f"<{LOGO_CID}>" and logo.get_content_disposition() == "inline"
    assert logo.get_content().startswith(b"\x89PNG")


def test_client_input_is_escaped_in_html_only(settings):
    settings.LEAD_NOTIFY_EMAILS = ["biuro@example.com"]
    payload = "<script>alert(1)</script>"
    lead = _lead(first_name=payload, last_name="O'Brien", **{**CONTACT, "notes": f"{payload}\n*gwiazdki*"})
    ScanLead.objects.filter(pk=lead.pk).update(language="en")
    send_lead_emails(lead.pk)
    for message in mail.outbox:
        html = _html(message)
        assert "<script" not in html and "&lt;script&gt;" in html
        assert payload in message.body and "*gwiazdki*" in html
    assert "O'Brien" in mail.outbox[1].subject


def test_notification_contact_and_map_links(settings):
    settings.LEAD_NOTIFY_EMAILS = ["biuro@example.com"]
    lead = _lead(latitude="54.500000", longitude="18.500000", location_source="pin", **VARIANTS["scan"])
    with translation.override("pl"):
        send_notification(lead)
    message = mail.outbox[0]
    html = _html(message)
    assert 'href="tel:+48600700800"' in html and 'href="mailto:anna@example.com"' in html
    assert "https://www.openstreetmap.org/?mlat=54.5" in html and lead.map_url in message.body


def test_contact_mail_does_not_enlarge_phone(settings):
    """W kontakcie wyeksponowana jest wiadomość, telefon to zwykły wiersz."""
    settings.LEAD_NOTIFY_EMAILS = ["biuro@example.com"]
    send_lead_emails(_lead(**VARIANTS["contact"]).pk)
    for message in mail.outbox:
        assert 'class="main-value"' not in _html(message) and "Druga linia" in _html(message)


def test_limit_alert_has_both_versions(settings):
    settings.LEAD_NOTIFY_EMAILS = ["biuro@example.com"]
    send_global_limit_alert(50)
    assert "ponad 50 zgłoszeń" in mail.outbox[0].body and "ponad 50 zgłoszeń" in _html(mail.outbox[0])


def test_limit_alert_without_recipients_sends_nothing(settings):
    settings.LEAD_NOTIFY_EMAILS = []
    send_global_limit_alert(50)
    assert mail.outbox == []
