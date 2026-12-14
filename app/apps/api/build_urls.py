from django.urls import path

from . import build_views as views

app_name = "build_api"

urlpatterns = [
    path("catalog/", views.BuildCatalogView.as_view(), name="catalog"),
]
