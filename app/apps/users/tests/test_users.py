import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

pytestmark = pytest.mark.django_db
User = get_user_model()


def test_create_user_normalizes_email():
    user = User.objects.create_user(email="Admin@Example.COM", password="Mocne-haslo-123")
    assert user.email == "admin@example.com"
    assert user.check_password("Mocne-haslo-123")


def test_admin_login_with_email(client):
    User.objects.create_superuser(email="admin@example.com", password="Mocne-haslo-123")
    response = client.post(
        reverse("admin:login"), {"username": "admin@example.com", "password": "Mocne-haslo-123", "next": "/admin/"}
    )
    assert response.status_code == 302
    assert client.get(reverse("admin:index")).status_code == 200


def test_admin_add_user(admin_client):
    response = admin_client.post(
        reverse("admin:users_customuser_add"),
        {
            "email": "nowy@example.com",
            "usable_password": "true",
            "password1": "Bardzo-trudne-77",
            "password2": "Bardzo-trudne-77",
        },
    )
    assert response.status_code == 302, response.content.decode()[:2000]
    assert User.objects.get(email="nowy@example.com").check_password("Bardzo-trudne-77")
