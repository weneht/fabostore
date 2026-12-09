from django.urls import path

from . import public_lead_views as lead_views
from . import public_views as views

app_name = "public_api"

urlpatterns = [
    path("search/", views.PublicSearchView.as_view(), name="search"),
    path("catalog/", views.PublicCatalogView.as_view(), name="catalog"),
    path("brands/", views.PublicBrandListView.as_view(), name="brands"),
    path("brands/<slug:brand_slug>/", views.PublicBrandDetailView.as_view(), name="brand"),
    path("leads/config/", lead_views.PublicLeadConfigView.as_view(), name="lead-config"),
    path("leads/", lead_views.PublicLeadCreateView.as_view(), name="leads"),
    path(
        "brands/<slug:brand_slug>/models/<slug:model_slug>/",
        views.PublicBoatModelDetailView.as_view(),
        name="model",
    ),
]
