from django.contrib.auth.decorators import login_not_required
from django.shortcuts import get_object_or_404, render
from django.utils.decorators import method_decorator
from django.views.generic import TemplateView

from .materials import ALTERNATIVE_MATERIALS
from .models import BoatBrand, BoatModel
from .queries import (
    SEARCH_MIN_LENGTH,
    normalize_search_query,
    published_brands,
    published_decks_prefetch,
    search_boat_models,
)


@method_decorator(login_not_required, name="dispatch")
class SearchView(TemplateView):
    """Wyszukiwarka modeli łodzi. Dla htmx zwraca tylko partial wyników."""

    template_name = "catalog/search.html"
    partial_template_name = "catalog/partials/search_results.html"

    def get_template_names(self):
        if getattr(self.request, "htmx", False) and not self.request.htmx.boosted:
            return [self.partial_template_name]
        return [self.template_name]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        query = normalize_search_query(self.request.GET.get("q"))
        too_short = bool(query) and len(query) < SEARCH_MIN_LENGTH
        results = search_boat_models(query=query)
        context.update({"query": query, "results": results, "too_short": too_short, "min_length": SEARCH_MIN_LENGTH})
        return context


@method_decorator(login_not_required, name="dispatch")
class BrandListView(TemplateView):
    template_name = "catalog/brand_list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["brands"] = published_brands()
        context["materials"] = ALTERNATIVE_MATERIALS
        return context


@login_not_required
def brand_detail(request, brand_slug):
    brand = get_object_or_404(BoatBrand.objects.published(), slug=brand_slug)
    boat_models = (
        BoatModel.objects.published()
        .filter(brand=brand)
        .select_related("brand")
        .prefetch_related(published_decks_prefetch())
        .order_by("name")
    )
    return render(request, "catalog/brand_detail.html", {"brand": brand, "boat_models": boat_models})


@login_not_required
def model_detail(request, brand_slug, model_slug):
    boat_model = get_object_or_404(
        BoatModel.objects.published().select_related("brand").prefetch_related(published_decks_prefetch()),
        brand__slug=brand_slug,
        slug=model_slug,
    )
    decks = boat_model.published_decks
    deck_brands = sorted({label for deck in decks for label in deck.deck_brand_labels})
    return render(
        request,
        "catalog/model_detail.html",
        {
            "boat_model": boat_model,
            "brand": boat_model.brand,
            "decks": decks,
            "deck_brands": deck_brands,
            "materials": ALTERNATIVE_MATERIALS,
        },
    )
