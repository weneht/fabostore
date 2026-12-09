from django.urls import path
from django.utils.translation import gettext_lazy as _

from . import views

app_name = "catalog"

urlpatterns = [
    path(_("szukaj/"), views.SearchView.as_view(), name="search"),
    path(_("katalog/"), views.BrandListView.as_view(), name="brands"),
    path(_("katalog/<slug:brand_slug>/"), views.brand_detail, name="brand"),
    path(_("katalog/<slug:brand_slug>/<slug:model_slug>/"), views.model_detail, name="model"),
]
