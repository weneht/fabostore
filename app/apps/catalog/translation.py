"""Pola tłumaczone (PL/EN) — wartości wysyła fabo; brak EN → fallback do PL."""

from modeltranslation.translator import TranslationOptions, register

from .models import BoatModel, Deck


@register(BoatModel)
class BoatModelTranslationOptions(TranslationOptions):
    fields = ("description",)


@register(Deck)
class DeckTranslationOptions(TranslationOptions):
    fields = ("name", "description")
