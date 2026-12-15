import pytest
from django.urls import reverse

from common.request import get_client_ip


def test_client_ip_ignores_spoofed_forwarded_for(rf):
    # Klient podrobił pierwszy wpis; proxy dopisało prawdziwy adres na końcu
    request = rf.get("/", HTTP_X_FORWARDED_FOR="1.2.3.4, 203.0.113.7", REMOTE_ADDR="172.18.0.5")
    assert get_client_ip(request) == "203.0.113.7"
    assert get_client_ip(rf.get("/", REMOTE_ADDR="10.0.0.1")) == "10.0.0.1"


@pytest.mark.django_db
def test_healthcheck(client):
    response = client.get("/healthz/")
    assert response.status_code == 200 and response.json()["status"] == "ok"


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/", "/katalog/", "/skanowanie/", "/logowanie/", "/en/", "/sw.js"])
def test_no_public_pages(client, path):
    """fabostore to backend — strony są na vendeck.com."""
    assert client.get(path).status_code == 404


@pytest.mark.django_db
def test_api_404_is_json(client):
    response = client.get("/api/nie-ma/")
    assert response.status_code == 404
    assert response.json() == {"detail": "Nie znaleziono."}


@pytest.mark.django_db
def test_admin_login_page(client):
    assert client.get(reverse("admin:login")).status_code == 200
    response = client.get(reverse("admin:index"))
    assert response.status_code == 302 and response.url.startswith(reverse("admin:login"))


def test_error_mail_to_admins_is_throttled(settings, mailoutbox):
    """Błąd (ERROR) idzie mailem do ADMINS; ten sam błąd w oknie 15 min — tylko raz."""
    import logging

    settings.ADMINS = ["admin@example.com"]
    log = logging.getLogger("apps.test")
    log.error("Synchronizacja nie powiodła się")
    log.error("Synchronizacja nie powiodła się")
    log.error("Inny błąd")
    assert len(mailoutbox) == 2
    assert mailoutbox[0].to == ["admin@example.com"]
    assert mailoutbox[0].subject.startswith("[fabostore] ")


def test_no_error_mail_without_admins(settings, mailoutbox):
    import logging

    settings.ADMINS = []
    logging.getLogger("apps.test").error("Błąd bez odbiorców")
    assert mailoutbox == []


def test_disallowed_host_does_not_mail(settings, mailoutbox, client):
    """Skanery z obcym nagłówkiem Host — bez maili."""
    settings.ADMINS = ["admin@example.com"]
    client.get("/api/public/v1/leads/config/", HTTP_HOST="skaner.example")
    assert mailoutbox == []
