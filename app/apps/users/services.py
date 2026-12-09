"""Serwisy logowania, blokady kont i zarządzania kontami monterów."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.models import Group
from django.db import transaction
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from .models import LoginAttempt
from .permission_groups import GROUP_INSTALLER

logger = logging.getLogger("apps.users")
User = get_user_model()


def generic_login_error() -> str:
    return _("Nieprawidłowy e-mail lub hasło.")


def locked_account_error() -> str:
    return _("Konto zablokowane — skontaktuj się z administratorem.")


@dataclass(frozen=True)
class PreLoginCheckResult:
    allowed: bool
    message: str = ""


def get_client_ip(request) -> str:
    """Adres IP klienta.

    Bierze OSTATNI wpis X-Forwarded-For — dopisuje go nasz nginx (jedyne proxy).
    Wcześniejsze wpisy podaje klient, więc można je podrobić (obejście limitów).
    """
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return request.META.get("REMOTE_ADDR", "") or "0.0.0.0"


def get_user_agent(request) -> str:
    return (request.META.get("HTTP_USER_AGENT") or "")[:512]


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def _failed_attempts_qs(*, email: str, ip_address: str | None = None):
    window_start = timezone.now() - timedelta(seconds=settings.LOGIN_ATTEMPT_WINDOW_SECONDS)
    qs = LoginAttempt.objects.filter(email=email, success=False, attempted_at__gte=window_start)
    if ip_address is not None:
        qs = qs.filter(ip_address=ip_address)
    return qs


def pre_login_check(*, email: str, ip_address: str) -> PreLoginCheckResult:
    """Sprawdza blokadę konta i limit prób przed logowaniem."""
    normalized = normalize_email(email)
    if not normalized:
        return PreLoginCheckResult(allowed=True)
    user = User.objects.filter(email=normalized).first()
    if user and user.is_locked:
        return PreLoginCheckResult(allowed=False, message=locked_account_error())
    if _failed_attempts_qs(email=normalized, ip_address=ip_address).count() >= settings.LOGIN_MAX_ATTEMPTS:
        return PreLoginCheckResult(allowed=False, message=generic_login_error())
    return PreLoginCheckResult(allowed=True)


def record_login_success(*, request, email: str) -> None:
    """Rejestruje udaną próbę logowania."""
    LoginAttempt.objects.create(email=normalize_email(email), ip_address=get_client_ip(request), success=True)


@transaction.atomic
def record_login_failure(*, request, email: str) -> str:
    """Rejestruje nieudaną próbę; blokuje konto po przekroczeniu progu. Zwraca komunikat błędu."""
    normalized = normalize_email(email)
    ip_address = get_client_ip(request)
    LoginAttempt.objects.create(email=normalized, ip_address=ip_address, success=False)

    user = User.objects.filter(email=normalized).first()
    if user and not user.is_locked and _failed_attempts_qs(email=normalized).count() >= settings.LOGIN_MAX_ATTEMPTS:
        lock_account(user=user)
        return locked_account_error()
    if user and user.is_locked:
        return locked_account_error()
    return generic_login_error()


def lock_account(*, user) -> None:
    """Blokuje konto użytkownika."""
    user.is_locked = True
    user.locked_at = timezone.now()
    user.save(update_fields=["is_locked", "locked_at"])
    logger.warning("Konto zablokowane user_id=%s", user.pk)


@transaction.atomic
def unlock_account(*, user) -> None:
    """Odblokowuje konto i czyści licznik nieudanych prób."""
    user.is_locked = False
    user.locked_at = None
    user.save(update_fields=["is_locked", "locked_at"])
    LoginAttempt.objects.filter(email=normalize_email(user.email), success=False).delete()


def change_own_password(*, user, new_password: str, request=None) -> None:
    """Zmienia hasło użytkownika i zdejmuje wymóg zmiany; utrzymuje sesję."""
    user.set_password(new_password)
    user.must_change_password = False
    user.save(update_fields=["password", "must_change_password"])
    if request is not None:
        update_session_auth_hash(request, user)


@transaction.atomic
def create_installer(*, email: str, first_name: str = "", last_name: str = "", phone: str = "", language: str = "pl"):
    """Zakłada konto montera bez hasła (hasło ustawia monter przez link z e-maila)."""
    user = User.objects.create_user(
        email=normalize_email(email),
        password=None,
        first_name=first_name,
        last_name=last_name,
        phone=phone,
        language=language,
        must_change_password=False,
    )
    group, _ = Group.objects.get_or_create(name=GROUP_INSTALLER)
    user.groups.add(group)
    return user


def send_set_password_email(*, user, request=None) -> None:
    """Wysyła link do ustawienia hasła (mechanizm password reset Django)."""
    form = PasswordResetForm(data={"email": user.email})
    if not form.is_valid():
        return
    # Konto bez hasła (unusable) też musi dostać link — Django domyślnie je pomija
    form.get_users = lambda email: [user] if user.is_active else []
    with translation.override(user.language or settings.LANGUAGE_CODE):
        _save_reset_form(form=form, request=request)
    logger.info("Wysłano link ustawienia hasła user_id=%s", user.pk)


def _save_reset_form(*, form, request) -> None:
    site_url = settings.SITE_URL
    domain = site_url.split("://", 1)[-1]
    form.save(
        request=request,
        domain_override=domain,
        use_https=site_url.startswith("https://"),
        subject_template_name="users/emails/set_password_subject.txt",
        email_template_name="users/emails/set_password_email.txt",
        extra_email_context={"site_url": site_url},
    )


def purge_old_login_attempts(*, days: int | None = None) -> int:
    """Usuwa wpisy prób logowania starsze niż LOGIN_ATTEMPT_RETENTION_DAYS (adresy IP — RODO)."""
    days = days if days is not None else settings.LOGIN_ATTEMPT_RETENTION_DAYS
    cutoff = timezone.now() - timedelta(days=days)
    deleted, _ = LoginAttempt.objects.filter(attempted_at__lt=cutoff).delete()
    if deleted:
        logger.info("Usunięto stare próby logowania: %s", deleted)
    return deleted
