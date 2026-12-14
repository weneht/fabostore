from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.http import JsonResponse
from django.utils import translation
from django.utils.cache import get_conditional_response, patch_cache_control, set_response_etag
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from rest_framework.permissions import AllowAny
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .permissions import HasBuildAPIKey


@method_decorator(login_not_required, name="dispatch")
class FaboAPIView(APIView):
    """Bazowy widok API dla fabo: uwierzytelnianie kluczem API (HasAPIKey), bez sesji."""


@method_decorator(login_not_required, name="dispatch")
class PublicAPIView(APIView):
    """Bazowy widok publicznego API dla vendeck.com: bez klucza i sesji, limit z IP (scope ``public``).

    - język z parametru ``?lang=pl|en`` (domyślnie PL; brak tłumaczenia EN → PL),
    - odpowiedź GET 200: ``Cache-Control: public, max-age=cache_max_age`` + ETag (``If-None-Match`` → 304);
      ``cache_max_age = None`` → ``no-store`` (odpowiedzi jednorazowe, np. token formularza),
    - pozostałe odpowiedzi: ``no-store``.

    CORS (vendeck.com) dodaje ``corsheaders`` dla ścieżek ``/api/public/``.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "public"
    cache_max_age = 300
    cache_public = True

    def dispatch(self, request, *args, **kwargs):
        language = request.GET.get("lang") or settings.LANGUAGE_CODE
        if language not in dict(settings.LANGUAGES):
            return JsonResponse({"lang": [_("Nieobsługiwany język: %(lang)s.") % {"lang": language[:10]}]}, status=400)
        with translation.override(language):
            response = super().dispatch(request, *args, **kwargs)
            # Render w aktywnym języku (teksty tłumaczone leniwie) i przed liczeniem ETag
            if hasattr(response, "render") and not getattr(response, "is_rendered", True):
                response.render()
        response["Content-Language"] = language
        cacheable = request.method in ("GET", "HEAD") and response.status_code == 200 and self.cache_max_age
        if not cacheable:
            patch_cache_control(response, no_store=True)
            return response
        patch_cache_control(
            response, max_age=self.cache_max_age, **({"public": True} if self.cache_public else {"private": True})
        )
        set_response_etag(response)
        return get_conditional_response(request, etag=response["ETag"], response=response)


class BuildAPIView(PublicAPIView):
    """Bazowy widok API buildu vendeck.com (``/api/build/v1/``): wymaga klucza ``BuildAPIKey``, bez sesji.

    Odpowiedzi jak w publicznym API (język ``?lang=``, ETag), ale ``Cache-Control: private`` (dane za kluczem
    nie trafiają do współdzielonych cache'y). Bez CORS — wołany tylko z Node (build strony), nie z przeglądarki.
    """

    permission_classes = [HasBuildAPIKey]
    throttle_scope = "build"
    cache_public = False
