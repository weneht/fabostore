import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.urls import reverse

from apps.users.services import create_installer, send_set_password_email

pytestmark = pytest.mark.django_db
User = get_user_model()


@pytest.fixture
def installer(db):
    user = create_installer(email="Monter@Example.com", first_name="Piotr")
    user.set_password("Mocne-haslo-123")
    user.save()
    return user


def test_create_installer_group_and_permission(installer):
    assert installer.email == "monter@example.com"
    assert installer.groups.filter(name="INSTALLER").exists()
    assert installer.has_perm("users.access_installer_area")


def test_set_password_email_and_flow(client, db):
    user = create_installer(email="nowy@example.com")
    assert not user.has_usable_password()
    send_set_password_email(user=user)
    assert len(mail.outbox) == 1
    body = mail.outbox[0].body
    link = next(line for line in body.splitlines() if "/konto/ustaw-haslo/" in line)
    path = link.split("://", 1)[1].split("/", 1)[1]
    response = client.get("/" + path, follow=True)
    assert response.status_code == 200
    form_url = response.redirect_chain[-1][0]
    response = client.post(form_url, {"new_password1": "Bardzo-trudne-77", "new_password2": "Bardzo-trudne-77"})
    assert response.status_code == 302
    user.refresh_from_db()
    assert user.check_password("Bardzo-trudne-77")


def test_account_requires_login(client):
    response = client.get(reverse("users:account"))
    assert response.status_code == 302
    assert reverse("users:login") in response.url


def test_login_and_account(client, installer):
    response = client.post(reverse("users:login"), {"username": "monter@example.com", "password": "Mocne-haslo-123"})
    assert response.status_code == 302
    assert client.get(reverse("users:account")).status_code == 200


def test_lockout_after_failures(client, installer, settings):
    for _ in range(settings.LOGIN_MAX_ATTEMPTS):
        client.post(reverse("users:login"), {"username": installer.email, "password": "zle"})
    installer.refresh_from_db()
    assert installer.is_locked
    response = client.post(reverse("users:login"), {"username": installer.email, "password": "Mocne-haslo-123"})
    assert response.status_code == 400


def test_change_password(client, installer):
    client.force_login(installer)
    response = client.post(
        reverse("users:account"),
        {
            "old_password": "Mocne-haslo-123",
            "new_password1": "Inne-haslo-456",
            "new_password2": "Inne-haslo-456",
        },
    )
    assert response.status_code == 302
    installer.refresh_from_db()
    assert installer.check_password("Inne-haslo-456")
    # Sesja zachowana po zmianie hasła
    assert client.get(reverse("users:account")).status_code == 200


def test_must_change_password_redirect(client, installer):
    installer.must_change_password = True
    installer.save()
    client.force_login(installer)
    response = client.get(reverse("pages:home"))
    assert response.status_code == 302 and response.url == reverse("users:account")
    client.post(
        reverse("users:account"),
        {
            "old_password": "Mocne-haslo-123",
            "new_password1": "Inne-haslo-456",
            "new_password2": "Inne-haslo-456",
        },
    )
    installer.refresh_from_db()
    assert not installer.must_change_password
    assert client.get(reverse("pages:home")).status_code == 200


def test_admin_add_installer(admin_client):
    response = admin_client.post(
        reverse("admin:users_customuser_add"),
        {
            "email": "admin-add@example.com",
            "first_name": "Ewa",
            "last_name": "M",
            "phone": "",
            "language": "pl",
            "send_link": "on",
        },
    )
    assert response.status_code == 302, response.content.decode()[:3000]
    user = User.objects.get(email="admin-add@example.com")
    assert user.groups.filter(name="INSTALLER").exists()
    assert len(mail.outbox) == 1


@pytest.mark.django_db
def test_purge_old_login_attempts():
    from datetime import timedelta

    from django.utils import timezone

    from apps.users.models import LoginAttempt
    from apps.users.services import purge_old_login_attempts

    old = LoginAttempt.objects.create(email="a@example.com", ip_address="10.0.0.1")
    LoginAttempt.objects.filter(pk=old.pk).update(attempted_at=timezone.now() - timedelta(days=91))
    LoginAttempt.objects.create(email="a@example.com", ip_address="10.0.0.1")
    assert purge_old_login_attempts(days=90) == 1
    assert LoginAttempt.objects.count() == 1


def test_client_ip_ignores_spoofed_forwarded_for(rf):
    from apps.users.services import get_client_ip

    # Klient podrobił pierwszy wpis; nginx dopisał prawdziwy adres na końcu
    request = rf.get("/", HTTP_X_FORWARDED_FOR="1.2.3.4, 203.0.113.7", REMOTE_ADDR="172.18.0.5")
    assert get_client_ip(request) == "203.0.113.7"
    assert get_client_ip(rf.get("/", REMOTE_ADDR="10.0.0.1")) == "10.0.0.1"


def test_login_redirects_to_next_or_home(client, installer):
    credentials = {"username": installer.email, "password": "Mocne-haslo-123"}
    brands = reverse("catalog:brands")
    response = client.post(f"{reverse('users:login')}?next={brands}", {**credentials, "next": brands})
    assert response.url == brands
    client.logout()
    response = client.post(reverse("users:login"), credentials)
    assert response.url == reverse("pages:home")
    client.logout()
    # Zewnętrzny adres w next jest ignorowany
    response = client.post(reverse("users:login"), {**credentials, "next": "https://evil.example.com/"})
    assert response.url == reverse("pages:home")


def test_login_link_carries_current_page(client):
    body = client.get(reverse("catalog:brands")).content.decode()
    assert f'{reverse("users:login")}?next={reverse("catalog:brands")}"' in body


def test_user_menu_admin_only_for_staff(client, installer):
    client.force_login(installer)
    body = client.get(reverse("pages:home")).content.decode()
    assert reverse("users:logout") in body and reverse("users:account") in body
    assert reverse("admin:index") not in body
    installer.is_staff = True
    installer.save(update_fields=["is_staff"])
    assert reverse("admin:index") in client.get(reverse("pages:home")).content.decode()
