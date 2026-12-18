from decimal import Decimal

from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _

from apps.catalog.materials import MATERIAL_CHOICES
from apps.catalog.models import BoatModel, Deck
from common.images import validate_image_upload

from .models import SHEET_COLOR_ADVISE, ScanLead
from .products import (
    LEGACY_PRODUCT_SLUGS,
    PRODUCT_SLUG_MAX_LENGTH,
    PRODUCT_SLUG_PATTERN,
    PRODUCTS_WITH_BOAT,
)

# Skanowanie/pomiar komunikujemy tylko w Polsce (claim C008) — w PL kraj podpowiadamy
SCAN_COUNTRY = "Polska"
ADDRESS_FIELDS = ("street", "postal_code", "city")
NOTES_MAX_LENGTH = 2000  # treść wiadomości w temacie contact


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.FileField):
    """Pole wielu plików (wzór z dokumentacji Django)."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"accept": "image/*", "multiple": True}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single_clean = super().clean
        if isinstance(data, (list, tuple)):
            return [single_clean(item, initial) for item in data if item]
        return [single_clean(data, initial)] if data else []


def split_full_name(full_name: str) -> tuple[str, str]:
    """„Imię i nazwisko” → (imię, nazwisko): podział po pierwszej spacji, z limitami pól."""
    first, _sep, last = " ".join(full_name.split()).partition(" ")
    return first[:80], last[:120]


class ScanLeadForm(forms.ModelForm):
    """Formularz publiczny „Zamów skanowanie” / „Zapytaj o wycenę”.

    Adres i pinezka są opcjonalne: gdy są — lead jest skanowaniem, gdy ich brak — zapytaniem o wycenę (serwis).
    """

    boat_model = forms.ModelChoiceField(
        queryset=BoatModel.objects.none(),
        required=False,
        label=_("Model łodzi z katalogu"),
        empty_label=_("— nie ma na liście —"),
    )
    deck = forms.ModelChoiceField(queryset=Deck.objects.none(), required=False, widget=forms.HiddenInput)
    full_name = forms.CharField(
        max_length=200,
        label=_("Imię i nazwisko"),
        widget=forms.TextInput(attrs={"autocomplete": "name"}),
    )
    photos = MultipleImageField(
        required=False,
        label=_("Zdjęcia łodzi"),
        help_text=_("Do %(count)s zdjęć: pokład, kokpit, rufa.") % {"count": settings.LEAD_MAX_PHOTOS},
    )
    consent_rodo = forms.BooleanField(
        required=True,
        label=_("Wyrażam zgodę na przetwarzanie moich danych w celu obsługi zgłoszenia."),
    )
    # Współrzędne z mapy: FloatField + zaokrąglenie do 6 miejsc (JS może przysłać więcej)
    latitude = forms.FloatField(required=False, widget=forms.HiddenInput)
    longitude = forms.FloatField(required=False, widget=forms.HiddenInput)
    location_accuracy_m = forms.FloatField(required=False, widget=forms.HiddenInput)
    # Honeypot — pole niewidoczne dla ludzi; boty je wypełniają
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))

    class Meta:
        model = ScanLead
        fields = (
            "email",
            "phone",
            "street",
            "postal_code",
            "city",
            "country",
            "latitude",
            "longitude",
            "location_source",
            "location_accuracy_m",
            "boat_model",
            "boat_brand_name",
            "boat_model_name",
            "deck",
            "material",
            "notes",
            "consent_rodo",
        )
        labels = {
            "email": _("E-mail"),
            "phone": _("Telefon"),
            "street": _("Ulica i numer"),
            "postal_code": _("Kod pocztowy"),
            "city": _("Miejscowość"),
            "country": _("Kraj"),
            "boat_brand_name": _("Marka łodzi"),
            "boat_model_name": _("Model łodzi"),
            "material": _("Materiał pokładu"),
            "notes": _("Uwagi"),
        }
        widgets = {
            # Ustawiane przez mapę (Alpine + Leaflet)
            "location_source": forms.HiddenInput,
            "notes": forms.Textarea(attrs={"rows": 4}),
            "email": forms.EmailInput(attrs={"autocomplete": "email", "inputmode": "email"}),
            "phone": forms.TextInput(attrs={"autocomplete": "tel", "inputmode": "tel"}),
            "street": forms.TextInput(attrs={"autocomplete": "street-address"}),
            "postal_code": forms.TextInput(attrs={"autocomplete": "postal-code"}),
            "city": forms.TextInput(attrs={"autocomplete": "address-level2"}),
            "country": forms.TextInput(attrs={"autocomplete": "country-name"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["boat_model"].queryset = (
            BoatModel.objects.published().select_related("brand").order_by("brand__name", "name")
        )
        self.fields["deck"].queryset = Deck.objects.published()
        # Bez JS / bez mapy pole nie przychodzi — wtedy „brak lokalizacji”
        self.fields["location_source"].required = False
        for name in (*ADDRESS_FIELDS, "country"):
            self.fields[name].required = False
        if (get_language() or "pl").startswith("pl"):
            self.fields["country"].initial = SCAN_COUNTRY
        self.fields["material"].choices = [("", _("— nie wiem, doradźcie —")), *MATERIAL_CHOICES]

    @property
    def is_spam(self) -> bool:
        return bool(self.data.get("website"))

    def clean_photos(self):
        photos = self.cleaned_data.get("photos") or []
        if len(photos) > settings.LEAD_MAX_PHOTOS:
            raise ValidationError(
                _("Możesz dodać maksymalnie %(count)s zdjęć."), params={"count": settings.LEAD_MAX_PHOTOS}
            )
        for photo in photos:
            validate_image_upload(photo)
        return photos

    def clean(self):
        cleaned = super().clean()
        self._clean_location(cleaned)
        self._clean_address(cleaned)
        if not cleaned.get("email") and not cleaned.get("phone") and "email" not in self.errors:
            self.add_error("email", _("Podaj e-mail albo telefon — wystarczy jedno."))
        boat_model = cleaned.get("boat_model")
        if not boat_model and not (cleaned.get("boat_brand_name") or cleaned.get("boat_model_name")):
            raise ValidationError(_("Wybierz model łodzi z listy albo wpisz markę i model."))
        deck = cleaned.get("deck")
        if deck and boat_model and deck.boat_model_id != boat_model.pk:
            cleaned["deck"] = None
        return cleaned

    def save(self, commit=True):
        """„Imię i nazwisko” → first_name / last_name (podział po pierwszej spacji)."""
        lead = super().save(commit=False)
        lead.first_name, lead.last_name = split_full_name(self.cleaned_data["full_name"])
        if commit:
            lead.save()
        return lead

    def _clean_address(self, cleaned: dict) -> None:
        """Adres w całości albo wcale; bez adresu nie zapisujemy kraju."""
        if not any(cleaned.get(name) for name in ADDRESS_FIELDS):
            cleaned["country"] = ""
            return
        for name in ADDRESS_FIELDS:
            if not cleaned.get(name) and name not in self.errors:
                self.add_error(name, _("Uzupełnij adres albo zostaw wszystkie jego pola puste."))

    def _clean_location(self, cleaned: dict) -> None:
        """Współrzędne tylko w parze i w zakresie; bez nich źródło = brak."""
        latitude, longitude = cleaned.get("latitude"), cleaned.get("longitude")
        valid = latitude is not None and longitude is not None and -90 <= latitude <= 90 and -180 <= longitude <= 180
        if not valid:
            cleaned["latitude"] = cleaned["longitude"] = cleaned["location_accuracy_m"] = None
            cleaned["location_source"] = ScanLead.LocationSource.NONE
            return
        cleaned["latitude"] = Decimal(str(round(latitude, 6)))
        cleaned["longitude"] = Decimal(str(round(longitude, 6)))
        if cleaned.get("location_source") in (None, "", ScanLead.LocationSource.NONE):
            cleaned["location_source"] = ScanLead.LocationSource.PIN
        accuracy = cleaned.get("location_accuracy_m")
        if cleaned["location_source"] == ScanLead.LocationSource.GPS and accuracy is not None and accuracy >= 0:
            cleaned["location_accuracy_m"] = round(accuracy)
        else:
            cleaned["location_accuracy_m"] = None


class ProductOrderForm(forms.ModelForm):
    """Formularz publiczny „Zamów produkt” (folia, primer, odbijacze…): bez łodzi, mapy i materiału.

    Rysunek, szkic lub zdjęcie (`photos`) są opcjonalne.

    Adres dostawy jest wymagany w całości. Model łodzi jest opcjonalny i tylko przy foli na szablony.
    """

    product = forms.CharField(
        max_length=PRODUCT_SLUG_MAX_LENGTH,
        validators=[RegexValidator(PRODUCT_SLUG_PATTERN, message=_("Niepoprawny identyfikator produktu."))],
        label=_("Produkt"),
    )
    quantity = forms.IntegerField(min_value=1, max_value=999, label=_("Ilość"))
    full_name = forms.CharField(
        max_length=200,
        label=_("Imię i nazwisko"),
        widget=forms.TextInput(attrs={"autocomplete": "name"}),
    )
    consent_rodo = forms.BooleanField(
        required=True,
        label=_("Wyrażam zgodę na przetwarzanie moich danych w celu obsługi zgłoszenia."),
    )
    # Rysunek, szkic albo zdjęcie (opcjonalnie) — ta sama obsługa i limity co zdjęcia łodzi
    photos = MultipleImageField(
        required=False,
        label=_("Rysunek lub zdjęcie"),
        help_text=_("Do %(count)s plików: rysunek, szkic lub zdjęcie.") % {"count": settings.LEAD_MAX_PHOTOS},
    )
    # Honeypot — pole niewidoczne dla ludzi; boty je wypełniają
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))

    class Meta:
        model = ScanLead
        fields = (
            "email",
            "phone",
            "street",
            "postal_code",
            "city",
            "country",
            "product",
            "product_name",
            "product_variant",
            "quantity",
            "boat_model_name",
            "notes",
            "consent_rodo",
        )
        labels = {
            "email": _("E-mail"),
            "phone": _("Telefon"),
            "street": _("Ulica i numer"),
            "postal_code": _("Kod pocztowy"),
            "city": _("Miejscowość"),
            "country": _("Kraj"),
            "product_name": _("Nazwa produktu"),
            "product_variant": _("Wariant"),
            "boat_model_name": _("Model łodzi"),
            "notes": _("Uwagi"),
        }
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4}),
            "email": forms.EmailInput(attrs={"autocomplete": "email", "inputmode": "email"}),
            "phone": forms.TextInput(attrs={"autocomplete": "tel", "inputmode": "tel"}),
            "street": forms.TextInput(attrs={"autocomplete": "street-address"}),
            "postal_code": forms.TextInput(attrs={"autocomplete": "postal-code"}),
            "city": forms.TextInput(attrs={"autocomplete": "address-level2"}),
            "country": forms.TextInput(attrs={"autocomplete": "country-name"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in (*ADDRESS_FIELDS, "country"):
            self.fields[name].required = True
        if (get_language() or "pl").startswith("pl"):
            self.fields["country"].initial = SCAN_COUNTRY

    @property
    def is_spam(self) -> bool:
        return bool(self.data.get("website"))

    clean_photos = ScanLeadForm.clean_photos

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("email") and not cleaned.get("phone") and "email" not in self.errors:
            self.add_error("email", _("Podaj e-mail albo telefon — wystarczy jedno."))
        slug = cleaned.get("product")
        if slug in LEGACY_PRODUCT_SLUGS:
            # Produkt historyczny: nazwę zna serwer (tłumaczona), nazwy z żądania nie zapisujemy
            cleaned["product_name"] = ""
        elif slug and not cleaned.get("product_name") and "product_name" not in self.errors:
            self.add_error("product_name", _("Podaj nazwę produktu."))
        if slug not in PRODUCTS_WITH_BOAT:
            cleaned["boat_model_name"] = ""
        return cleaned

    def save(self, commit=True):
        lead = super().save(commit=False)
        lead.first_name, lead.last_name = split_full_name(self.cleaned_data["full_name"])
        if commit:
            lead.save()
        return lead


class TopicRequestForm(forms.ModelForm):
    """Baza zapytań tematycznych (arkusze, stocznia): bez łodzi, mapy, zdjęć i materiału.

    Adres, jeśli jest, to adres dostawy; nie zmienia rodzaju zgłoszenia (zawsze wycena).
    """

    topic = ScanLead.Topic.GENERAL
    full_name = forms.CharField(
        max_length=200,
        label=_("Imię i nazwisko"),
        widget=forms.TextInput(attrs={"autocomplete": "name"}),
    )
    company_name = forms.CharField(
        max_length=120, label=_("Firma"), widget=forms.TextInput(attrs={"autocomplete": "organization"})
    )
    consent_rodo = forms.BooleanField(
        required=True,
        label=_("Wyrażam zgodę na przetwarzanie moich danych w celu obsługi zgłoszenia."),
    )
    # Honeypot — pole niewidoczne dla ludzi; boty je wypełniają
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))

    class Meta:
        model = ScanLead
        fields = ("email", "phone", "company_name", "country", "notes", "consent_rodo")
        labels = {
            "email": _("E-mail"),
            "phone": _("Telefon"),
            "country": _("Kraj"),
            "notes": _("Uwagi"),
        }
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4}),
            "email": forms.EmailInput(attrs={"autocomplete": "email", "inputmode": "email"}),
            "phone": forms.TextInput(attrs={"autocomplete": "tel", "inputmode": "tel"}),
            "country": forms.TextInput(attrs={"autocomplete": "country-name"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "country" in self.fields:
            self.fields["country"].required = True
        self.instance.topic = self.topic

    @property
    def is_spam(self) -> bool:
        return bool(self.data.get("website"))

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("email") and not cleaned.get("phone") and "email" not in self.errors:
            self.add_error("email", _("Podaj e-mail albo telefon — wystarczy jedno."))
        return cleaned

    def save(self, commit=True):
        lead = super().save(commit=False)
        lead.first_name, lead.last_name = split_full_name(self.cleaned_data["full_name"])
        if commit:
            lead.save()
        return lead


class SheetsQuoteForm(TopicRequestForm):
    """Zapytanie o arkusze pianki: firma, kolor, liczba arkuszy, kraj (adres dostawy)."""

    topic = ScanLead.Topic.SHEETS
    sheet_color = forms.CharField(max_length=80, label=_("Kolor arkusza"))
    quantity = forms.IntegerField(min_value=1, max_value=999, label=_("Liczba arkuszy"))

    class Meta(TopicRequestForm.Meta):
        fields = (
            "email",
            "phone",
            "company_name",
            "sheet_color",
            "quantity",
            "country",
            "city",
            "postal_code",
            "notes",
            "consent_rodo",
        )
        labels = {
            **TopicRequestForm.Meta.labels,
            "city": _("Miejscowość"),
            "postal_code": _("Kod pocztowy"),
        }
        widgets = {
            **TopicRequestForm.Meta.widgets,
            "postal_code": forms.TextInput(attrs={"autocomplete": "postal-code"}),
            "city": forms.TextInput(attrs={"autocomplete": "address-level2"}),
        }

    def clean_sheet_color(self):
        value = " ".join(self.cleaned_data["sheet_color"].split())
        return SHEET_COLOR_ADVISE if value.lower() == SHEET_COLOR_ADVISE else value


class ShipyardRequestForm(TopicRequestForm):
    """Zapytanie stoczni: firma, kraj, modele łodzi i ilości w roku (bez plików w etapie 1)."""

    topic = ScanLead.Topic.SHIPYARD
    boat_models = forms.CharField(
        max_length=2000,
        label=_("Modele łodzi i ilości w roku"),
        widget=forms.Textarea(attrs={"rows": 4}),
    )

    class Meta(TopicRequestForm.Meta):
        fields = ("email", "phone", "company_name", "country", "boat_models", "notes", "consent_rodo")


class ContactRequestForm(TopicRequestForm):
    """Zwykła wiadomość ze strony Kontakt: imię i nazwisko, e-mail lub telefon, treść, zgoda.

    Bez firmy, kraju, adresu, łodzi i zdjęć. Treść wiadomości to ``notes`` (osobnego pola nie ma).
    """

    topic = ScanLead.Topic.CONTACT
    company_name = None  # usuwa pole odziedziczone z TopicRequestForm
    notes = forms.CharField(
        max_length=NOTES_MAX_LENGTH,
        label=_("Wiadomość"),
        widget=forms.Textarea(attrs={"rows": 6}),
    )

    class Meta(TopicRequestForm.Meta):
        fields = ("email", "phone", "notes", "consent_rodo")


# Formularze zapytań tematycznych wg wartości pola ``topic``
TOPIC_FORMS = {
    ScanLead.Topic.SHEETS.value: SheetsQuoteForm,
    ScanLead.Topic.SHIPYARD.value: ShipyardRequestForm,
    ScanLead.Topic.CONTACT.value: ContactRequestForm,
}
