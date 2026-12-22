"""API dla fabo. Katalog: PUT = idempotentny upsert, DELETE = ukrycie. Leady: pull + ack (= usunięcie) + delete."""

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.response import Response

from apps.catalog import services as catalog_services
from apps.catalog.exceptions import CatalogSyncError
from apps.leads.models import ScanLead
from apps.leads.services import (
    LeadNotFound,
    LeadNotReady,
    LeadPhotosMismatch,
    acknowledge_lead,
    delete_lead,
    was_deleted,
)
from common.media import serve_private_file

from .base import FaboAPIView
from .serializers import (
    BoatBrandInSerializer,
    BoatModelInSerializer,
    CatalogBulkSerializer,
    DeckImageInSerializer,
    DeckInSerializer,
    LeadAckInSerializer,
    LeadAckMismatchSerializer,
    ScanLeadOutSerializer,
    UpsertResultSerializer,
)


def _upsert_response(*, external_id: str, created: bool, skipped: bool = False) -> Response:
    payload = {"external_id": external_id, "created": created, "skipped": skipped}
    return Response(payload, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


def _sync_error(exc: CatalogSyncError) -> Response:
    return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)


class BoatBrandView(FaboAPIView):
    @extend_schema(request=BoatBrandInSerializer, responses=UpsertResultSerializer, summary="Upsert marki łodzi")
    def put(self, request, external_id):
        serializer = BoatBrandInSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        _, created = catalog_services.upsert_boat_brand(external_id=external_id, **serializer.validated_data)
        return _upsert_response(external_id=external_id, created=created)

    @extend_schema(request=None, responses={204: None}, summary="Ukrycie marki łodzi")
    def delete(self, request, external_id):
        catalog_services.hide_boat_brand(external_id=external_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class BoatModelView(FaboAPIView):
    @extend_schema(request=BoatModelInSerializer, responses=UpsertResultSerializer, summary="Upsert modelu łodzi")
    def put(self, request, external_id):
        serializer = BoatModelInSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            _, created = catalog_services.upsert_boat_model(external_id=external_id, **serializer.validated_data)
        except CatalogSyncError as exc:
            return _sync_error(exc)
        return _upsert_response(external_id=external_id, created=created)

    @extend_schema(request=None, responses={204: None}, summary="Ukrycie modelu łodzi")
    def delete(self, request, external_id):
        catalog_services.hide_boat_model(external_id=external_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class DeckView(FaboAPIView):
    @extend_schema(
        request=DeckInSerializer, responses=UpsertResultSerializer, summary="Upsert pokładu z wariantami (pełny stan)"
    )
    def put(self, request, external_id):
        serializer = DeckInSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            _, created, skipped = catalog_services.upsert_deck(external_id=external_id, **serializer.validated_data)
        except CatalogSyncError as exc:
            return _sync_error(exc)
        return _upsert_response(external_id=external_id, created=created, skipped=skipped)

    @extend_schema(request=None, responses={204: None}, summary="Ukrycie pokładu")
    def delete(self, request, external_id):
        catalog_services.hide_deck(external_id=external_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class DeckImageView(FaboAPIView):
    parser_classes = (MultiPartParser,)

    @extend_schema(
        request={"multipart/form-data": DeckImageInSerializer},
        responses=UpsertResultSerializer,
        summary="Upload grafiki pokładu",
    )
    def put(self, request, deck_external_id, image_external_id):
        serializer = DeckImageInSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            _, created = catalog_services.upsert_deck_image(
                deck_external_id=deck_external_id,
                external_id=image_external_id,
                file=data["file"],
                kind=data["kind"],
                position=data["position"],
                variant_external_id=data["variant_external_id"],
                pattern=data["pattern"],
            )
        except CatalogSyncError as exc:
            return _sync_error(exc)
        return _upsert_response(external_id=image_external_id, created=created)

    @extend_schema(request=None, responses={204: None}, summary="Usunięcie grafiki pokładu")
    def delete(self, request, deck_external_id, image_external_id):
        catalog_services.delete_deck_image(deck_external_id=deck_external_id, external_id=image_external_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CatalogBulkView(FaboAPIView):
    parser_classes = (JSONParser,)

    @extend_schema(
        request=CatalogBulkSerializer,
        responses={200: dict},
        summary="Pełna synchronizacja katalogu (marki, modele, pokłady)",
    )
    def post(self, request):
        serializer = CatalogBulkSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            summary = catalog_services.bulk_sync_catalog(**serializer.validated_data)
        except CatalogSyncError as exc:
            return _sync_error(exc)
        return Response(summary)


class LeadListView(FaboAPIView):
    @extend_schema(
        parameters=[OpenApiParameter("status", str, enum=[s.value for s in ScanLead.Status], default="new")],
        responses=ScanLeadOutSerializer(many=True),
        summary="Lista leadów (domyślnie nowe)",
    )
    def get(self, request):
        status_filter = request.query_params.get("status", ScanLead.Status.NEW)
        if status_filter not in ScanLead.Status.values:
            return Response({"detail": "Nieznany status."}, status=status.HTTP_400_BAD_REQUEST)
        queryset = (
            ScanLead.objects.filter(status=status_filter, photos_ready_at__isnull=False)
            .select_related("boat_model", "deck")
            .prefetch_related("photos__lead")
            .order_by("created_at")
        )
        paginator = LimitOffsetPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = ScanLeadOutSerializer(page, many=True, context={"request": request})
        return paginator.get_paginated_response(serializer.data)


class LeadDetailView(FaboAPIView):
    @extend_schema(responses=ScanLeadOutSerializer, summary="Szczegóły leada")
    def get(self, request, public_id):
        lead = get_object_or_404(
            ScanLead.objects.filter(photos_ready_at__isnull=False).prefetch_related("photos__lead"),
            public_id=public_id,
        )
        return Response(ScanLeadOutSerializer(lead, context={"request": request}).data)

    @extend_schema(request=None, responses={204: None}, summary="Usunięcie leada na żądanie (RODO), idempotentne")
    def delete(self, request, public_id):
        lead = ScanLead.objects.filter(public_id=public_id).first()
        if lead is not None:
            delete_lead(lead=lead)
        elif not was_deleted(public_id=public_id):
            return Response({"detail": "Nie znaleziono."}, status=status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)


class LeadAckView(FaboAPIView):
    @extend_schema(
        request=LeadAckInSerializer,
        responses={204: None, 409: LeadAckMismatchSerializer},
        summary="Potwierdzenie pobrania leada — usuwa lead i zdjęcia z fabostore (idempotentne)",
    )
    def post(self, request, public_id):
        serializer = LeadAckInSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            acknowledge_lead(public_id=public_id, photo_ids=serializer.validated_data["photo_ids"])
        except (LeadNotFound, LeadNotReady):
            return Response({"detail": "Nie znaleziono."}, status=status.HTTP_404_NOT_FOUND)
        except LeadPhotosMismatch as exc:
            payload = {
                "detail": "Zestaw zdjęć nie zgadza się z leadem — nic nie usunięto.",
                "missing_photo_ids": exc.missing,
                "unexpected_photo_ids": exc.unexpected,
            }
            return Response(payload, status=status.HTTP_409_CONFLICT)
        return Response(status=status.HTTP_204_NO_CONTENT)


class LeadPhotoView(FaboAPIView):
    @extend_schema(responses={(200, "image/jpeg"): bytes}, summary="Pobranie zdjęcia leada")
    def get(self, request, public_id, photo_id):
        lead = get_object_or_404(ScanLead, public_id=public_id, photos_ready_at__isnull=False)
        photo = get_object_or_404(lead.photos, pk=photo_id)
        return serve_private_file(photo.image)
