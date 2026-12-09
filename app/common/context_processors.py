from urllib.parse import quote

from django.conf import settings


def _login_next(request) -> str:
    """Parametr ``?next=`` dla linku logowania — po zalogowaniu powrót na bieżącą stronę.

    Pomijany na stronach modułu users (logowanie, reset hasła), żeby nie wracać do nich po zalogowaniu.
    """
    match = getattr(request, "resolver_match", None)
    if match is not None and match.namespace == "users":
        return ""
    return "?next=" + quote(request.get_full_path(), safe="/")


def global_variables(request):
    return {
        "DEBUG": settings.DEBUG,
        "ENVMODE": settings.ENVMODE,
        "VERSION_TAG": settings.VERSION_TAG,
        "CSRF_COOKIE_NAME": settings.CSRF_COOKIE_NAME,
        "login_next": _login_next(request),
    }
