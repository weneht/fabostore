"""Pola tłumaczone (PL/EN/DE/CS) — wartości wysyła fabo (dziś PL i EN); fallback: EN → PL, DE/CS → EN → PL."""

from modeltranslation.translator import TranslationOptions, register

from .models import BoatModel, Deck


@register(BoatModel)
class BoatModelTranslationOptions(TranslationOptions):
    fields = ("description",)


@register(Deck)
class DeckTranslationOptions(TranslationOptions):
    fields = ("name", "description")
