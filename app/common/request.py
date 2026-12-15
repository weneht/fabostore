"""Dane klienta z żądania HTTP."""


def get_client_ip(request) -> str:
    """Adres IP klienta.

    Bierze OSTATNI wpis X-Forwarded-For — ustawia go Caddy (jedyne proxy; wpisy podane przez klienta odrzuca).
    Wcześniejsze wpisy podaje klient, więc można je podrobić (obejście limitów).
    """
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return request.META.get("REMOTE_ADDR", "") or "0.0.0.0"


def get_user_agent(request) -> str:
    return (request.META.get("HTTP_USER_AGENT") or "")[:512]
