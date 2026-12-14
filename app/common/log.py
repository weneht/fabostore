"""Powiadomienia mailowe o błędach (ADMINS) z ograniczeniem powtórzeń."""

import hashlib
import logging

from django.conf import settings
from django.core.cache import cache
from django.utils.log import AdminEmailHandler

# Ten sam błąd (logger + treść) wysyłamy najwyżej raz na to okno
THROTTLE_SECONDS = 15 * 60


class ThrottledAdminEmailHandler(AdminEmailHandler):
    """AdminEmailHandler bez zalewu maili: powtórka tego samego błędu w oknie THROTTLE_SECONDS jest pomijana.

    Przykład: baza niedostępna → healthcheck loguje błąd co 30 s, a mail przychodzi raz na 15 min.
    """

    def emit(self, record: logging.LogRecord) -> None:
        if not settings.ADMINS:
            return
        digest = hashlib.sha1(f"{record.name}|{record.getMessage()[:500]}".encode()).hexdigest()
        try:
            first = cache.add(f"mail-admins:{digest}", 1, timeout=THROTTLE_SECONDS)
        except Exception:  # noqa: BLE001 — cache (Redis) padł: lepiej wysłać mail niż go zgubić
            first = True
        if first:
            super().emit(record)
