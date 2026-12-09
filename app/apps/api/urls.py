from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from . import views

app_name = "api"

urlpatterns = [
    path("v1/boat-brands/<str:external_id>/", views.BoatBrandView.as_view(), name="boat-brand"),
    path("v1/boat-models/<str:external_id>/", views.BoatModelView.as_view(), name="boat-model"),
    path("v1/decks/<str:external_id>/", views.DeckView.as_view(), name="deck"),
    path(
        "v1/decks/<str:deck_external_id>/images/<str:image_external_id>/",
        views.DeckImageView.as_view(),
        name="deck-image",
    ),
    path("v1/catalog/bulk/", views.CatalogBulkView.as_view(), name="catalog-bulk"),
    path("v1/leads/", views.LeadListView.as_view(), name="leads"),
    path("v1/leads/<uuid:public_id>/", views.LeadDetailView.as_view(), name="lead"),
    path("v1/leads/<uuid:public_id>/ack/", views.LeadAckView.as_view(), name="lead-ack"),
    path("v1/leads/<uuid:public_id>/photos/<int:photo_id>/", views.LeadPhotoView.as_view(), name="lead-photo"),
    # Dokumentacja tylko dla admina (SERVE_PERMISSIONS)
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="api:schema"), name="docs"),
]
