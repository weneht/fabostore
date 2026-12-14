"""API buildu vendeck.com: cały widoczny katalog (tylko odczyt, klucz ``BuildAPIKey``). Opis: docs/API_BUILD.md."""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.response import Response

from apps.catalog import queries
from apps.catalog.materials import ALTERNATIVE_MATERIALS

from . import public_serializers as s
from .base import BuildAPIView

LANG_PARAM = OpenApiParameter(
    "lang", str, enum=["pl", "en", "de", "cs"], description="Język treści (domyślnie pl; brak EN → PL, brak DE/CS → EN)"
)


class BuildCatalogView(BuildAPIView):
    """Cały widoczny katalog jednym żądaniem — dla buildu vendeck.com (strony marek i modeli, indeks wyszukiwarki)."""

    @extend_schema(
        tags=["build"],
        summary="Cały katalog (build strony)",
        operation_id="build_catalog",
        parameters=[LANG_PARAM],
        responses=s.CatalogResponseSerializer,
    )
    def get(self, request):
        brands = queries.published_catalog()
        return Response(
            {
                "brands": s.CatalogBrandSerializer(brands, many=True, context={"request": request}).data,
                "materials": s.MaterialSerializer(ALTERNATIVE_MATERIALS, many=True).data,
            }
        )
