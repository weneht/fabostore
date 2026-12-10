"""Publiczne API dla vendeck.com: katalog pokładów i wyszukiwarka (tylko odczyt). Opis: docs/API_PUBLIC.md."""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from apps.catalog import queries
from apps.catalog.materials import ALTERNATIVE_MATERIALS

from . import public_serializers as s
from .base import PublicAPIView

LANG_PARAM = OpenApiParameter("lang", str, enum=["pl", "en", "de", "cs"], description="Język treści (domyślnie pl; brak EN → PL, brak DE/CS → EN)")
TAGS = ["public"]


def _materials() -> list:
    return s.MaterialSerializer(ALTERNATIVE_MATERIALS, many=True).data


class PublicSearchView(PublicAPIView):
    cache_max_age = 60

    @extend_schema(
        tags=TAGS,
        summary="Wyszukiwarka modeli łodzi",
        operation_id="public_search",
        parameters=[LANG_PARAM, OpenApiParameter("q", str, description="Marka, model łodzi lub nazwa pokładu")],
        responses=s.SearchResponseSerializer,
    )
    def get(self, request):
        query = queries.normalize_search_query(request.query_params.get("q"))
        results = queries.search_boat_models(query=query)
        return Response(
            {
                "query": query,
                "min_length": queries.SEARCH_MIN_LENGTH,
                "too_short": bool(query) and len(query) < queries.SEARCH_MIN_LENGTH,
                "results": s.BoatModelSummarySerializer(results, many=True, context={"request": request}).data,
            }
        )


class PublicBrandListView(PublicAPIView):
    @extend_schema(
        tags=TAGS,
        summary="Marki łodzi",
        operation_id="public_brand_list",
        parameters=[LANG_PARAM],
        responses=s.BrandListResponseSerializer,
    )
    def get(self, request):
        brands = queries.published_brands()
        return Response({"brands": s.BrandSerializer(brands, many=True, context={"request": request}).data})


class PublicBrandDetailView(PublicAPIView):
    @extend_schema(
        tags=TAGS,
        summary="Marka łodzi z modelami",
        operation_id="public_brand_detail",
        parameters=[LANG_PARAM],
        responses=s.BrandDetailSerializer,
    )
    def get(self, request, brand_slug):
        brand = queries.get_published_brand(slug=brand_slug)
        if brand is None:
            raise NotFound
        return Response(s.BrandDetailSerializer(brand, context={"request": request}).data)


class PublicBoatModelDetailView(PublicAPIView):
    @extend_schema(
        tags=TAGS,
        summary="Model łodzi z pokładami i wariantami",
        operation_id="public_boat_model_detail",
        parameters=[LANG_PARAM],
        responses=s.BoatModelResponseSerializer,
    )
    def get(self, request, brand_slug, model_slug):
        boat_model = queries.get_published_boat_model(brand_slug=brand_slug, model_slug=model_slug)
        if boat_model is None:
            raise NotFound
        data = s.BoatModelDetailSerializer(boat_model, context={"request": request}).data
        return Response({**data, "materials": _materials()})


class PublicCatalogView(PublicAPIView):
    """Cały widoczny katalog jednym żądaniem — dla buildu vendeck.com (statyczne strony marek i modeli)."""

    @extend_schema(
        tags=TAGS,
        summary="Cały katalog (build strony)",
        operation_id="public_catalog",
        parameters=[LANG_PARAM],
        responses=s.CatalogResponseSerializer,
    )
    def get(self, request):
        brands = queries.published_catalog()
        return Response(
            {
                "brands": s.CatalogBrandSerializer(brands, many=True, context={"request": request}).data,
                "materials": _materials(),
            }
        )
