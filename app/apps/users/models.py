from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models

from .managers import CustomUserManager


class CustomUser(AbstractUser):
    """Użytkownik logujący się e-mailem. Konta monterów zakłada administrator."""

    username = None
    email = models.EmailField("Adres e-mail", unique=True)

    phone = models.CharField("Telefon", max_length=32, blank=True)
    language = models.CharField("Język", max_length=8, choices=settings.LANGUAGES, default="pl")
    is_locked = models.BooleanField("Konto zablokowane", default=False)
    locked_at = models.DateTimeField("Data blokady", null=True, blank=True)
    must_change_password = models.BooleanField(
        "Wymagana zmiana hasła",
        default=False,
        help_text="Po zalogowaniu użytkownik musi ustawić nowe hasło.",
    )

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = CustomUserManager()

    class Meta:
        verbose_name = "Użytkownik"
        verbose_name_plural = "Użytkownicy"
        permissions = [
            ("access_installer_area", "Dostęp do strefy montera"),
        ]

    def __str__(self):
        full_name = self.get_full_name()
        return f"{full_name} <{self.email}>" if full_name else self.email


class LoginAttempt(models.Model):
    """Rejestr prób logowania do rate limitingu i blokady kont (wzór z fabo)."""

    email = models.EmailField(db_index=True)
    ip_address = models.GenericIPAddressField(db_index=True)
    success = models.BooleanField(default=False)
    attempted_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-attempted_at",)
        verbose_name = "Próba logowania"
        verbose_name_plural = "Próby logowania"
        indexes = [models.Index(fields=["email", "ip_address", "attempted_at"])]

    def __str__(self):
        return f"{self.email} @ {self.ip_address} [{'OK' if self.success else 'FAIL'}]"
