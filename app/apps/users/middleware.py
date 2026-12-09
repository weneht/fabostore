from django.shortcuts import redirect

# Widoki dostępne mimo wymogu zmiany hasła
_ALLOWED_URL_NAMES = {"account", "logout", "password_reset_confirm", "password_reset_complete"}


class ForcePasswordChangeMiddleware:
    """Użytkownik z ``must_change_password`` trafia na stronę konta, dopóki nie zmieni hasła."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated or not user.must_change_password:
            return None
        match = request.resolver_match
        if match is None:
            return None
        if match.namespace == "users" and match.url_name in _ALLOWED_URL_NAMES:
            return None
        if match.namespace in ("admin", "api") or request.path.startswith(("/admin/", "/api/", "/static/")):
            return None
        return redirect("users:account")
