# Publiczne API fabostore dla vendeck.com

Katalog pokładów, wyszukiwarka i formularz skanowania/wyceny (leady) dla strony vendeck.com. Woła je przeglądarka (wyszukiwarka) i build strony (statyczne strony marek i modeli). Plan całości: [PLAN_API_PUBLIC.md](PLAN_API_PUBLIC.md). API dla fabo (klucz API): [API_FABO.md](API_FABO.md).

Stan zgodny z kodem: `app/apps/api/public_*.py`, zapytania `app/apps/catalog/queries.py`.

## 1. Zasady ogólne

| | |
|---|---|
| Adres bazowy | `https://api.vendeck.com/api/public/v1/` (DEV: `http://localhost:8200/api/public/v1/`) |
| Uwierzytelnianie | brak (bez klucza, bez sesji i ciasteczek) |
| Metody | `GET`; `POST` tylko dla leadów (§5) |
| Język | `?lang=pl` (domyślnie), `en`, `de` lub `cs`; inny → `400 {"lang": [...]}`. Brak tłumaczenia EN → tekst PL; brak DE/CS → EN, potem PL (fabo wysyła dziś PL i EN). Nagłówek `Content-Language` |
| CORS | `Access-Control-Allow-Origin` tylko dla `CORS_ALLOWED_ORIGINS` (domyślnie `https://vendeck.com`, `https://www.vendeck.com`; w DEV też `http://localhost:8080`). Build strony (Node) CORS nie potrzebuje |
| Limit | `PUBLIC_API_THROTTLE_RATE` z jednego IP (domyślnie 120/min); po przekroczeniu `429` + `Retry-After` |
| Cache | `Cache-Control: public, max-age=300` (wyszukiwarka: 60) + `ETag`; `If-None-Match` → `304`. Konfiguracja formularza, `POST` i błędy: `no-store` |
| Błędy | `404 {"detail": "…"}` (komunikat w języku `lang`), `405` dla metod innych niż GET |
| Grafiki | bezwzględne URL-e (`/media/…`), publiczne; grafiki wzorów to raster z deformacją z fabo (norma `deck-drawing-protection`) |
| Schemat OpenAPI | `/api/docs/` (tag `public`) — po zalogowaniu jako admin |

Widoczność jak na stronach katalogu ([API_FABO.md §2.3](API_FABO.md)): tylko opublikowane marki, modele z co najmniej jednym widocznym pokładem i pokłady z opublikowanym wariantem. Odpowiedzi nie zawierają `external_id`, flag publikacji ani dat z fabo.

## 2. Obiekty

**Model łodzi — skrót** (`BoatModelSummary`, wyniki wyszukiwania i strona marki):

```json
{
  "id": 17,
  "brand": {"name": "Bayliner", "slug": "bayliner"},
  "name": "742 Cuddy",
  "slug": "742-cuddy",
  "year_from": 2008, "year_to": 2014, "years": "2008–2014",
  "decks_count": 1,
  "deck_brands": ["VENDECK"],
  "thumbnail": "https://api.vendeck.com/media/catalog/decks/123/456.png"
}
```

`id` — ID modelu w fabostore (pole `boat_model` formularza leada), nie ID z fabo. `thumbnail` — grafika pierwszego wariantu z grafiką, inaczej pierwsze zdjęcie realizacji, inaczej `null`. `years` — `"2008–2014"`, `"2008+"` albo `""`.

**Model łodzi — szczegóły** (`BoatModelDetail`) = skrót + `description` + `decks`:

```json
{
  "description": "…",
  "decks": [
    {
      "id": 42,
      "name": "Pokład teak szary",
      "description": "…",
      "deck_brands": ["VENDECK"],
      "variants": [
        {
          "deck_brand": "vendeck",
          "deck_brand_label": "VENDECK",
          "label": "VENDECK · Teak (03) / Black (01) · P3 · S2",
          "colors_label": "Teak (03) / Black (01)",
          "top_color": {"code": "03", "name": "Teak", "hex": "#876345"},
          "bottom_color": {"code": "01", "name": "Black", "hex": "#232320"},
          "pattern": "P3",
          "style": "S2",
          "image": "https://api.vendeck.com/media/…png"
        }
      ],
      "realization_images": ["https://api.vendeck.com/media/…jpg"]
    }
  ]
}
```

`id` pokładu — pole `deck` formularza leada. `top_color` / `bottom_color` — `null`, gdy fabo nie wysłało koloru; `image` — `null`, gdy wariant nie ma grafiki wzoru.

**Materiał alternatywny** (`Material`, lista statyczna w fabostore — informacja o usłudze, nie katalog z fabo):

```json
{"slug": "esthec", "name": "Esthec", "maker": "", "description": "…", "url": ""}
```

Slugi: `esthec`, `sikafloor`, `teak`, `evadek`. `name` i `description` w języku `lang`.

## 3. Endpointy

### `GET search/?q=…&lang=…` — wyszukiwarka

Szuka po marce, modelu łodzi i nazwie pokładu (bez polskich znaków, z tolerancją literówek), maks. 30 wyników w kolejności trafności. Fraza obcięta do 100 znaków.

```json
{"query": "baylin", "min_length": 2, "too_short": false, "results": [BoatModelSummary, …]}
```

Fraza krótsza niż `min_length` → `too_short: true`, `results: []`. Pusta fraza → `too_short: false`, `results: []`.

### `GET brands/` — marki

```json
{"brands": [{"name": "Bayliner", "slug": "bayliner", "logo": null, "models_count": 3}]}
```

### `GET brands/{brand_slug}/` — marka z modelami

```json
{"name": "Bayliner", "slug": "bayliner", "logo": null, "models": [BoatModelSummary, …]}
```

`404`, gdy marka niewidoczna albo bez widocznych modeli.

### `GET brands/{brand_slug}/models/{model_slug}/` — model łodzi

`BoatModelDetail` + `"materials": [Material, …]`. `404`, gdy model niewidoczny.

### `GET catalog/` — cały katalog (build strony)

```json
{
  "brands": [{"name": "…", "slug": "…", "logo": null, "models": [BoatModelDetail, …]}],
  "materials": [Material, …]
}
```

Jedno żądanie na język (`?lang=pl|en|de|cs`). Kolejność: marki i modele alfabetycznie, pokłady i warianty wg `position` z fabo.

## 4. Adresy (slugi)

Slugi marek i modeli powstają z nazw w fabo. **Zmiana nazwy w fabo zmienia slug**, więc i adres statycznej strony na vendeck.com (stary adres → 404 po przebudowie). Slug modelu jest unikalny w ramach marki.

## 5. Leady: formularz skanowania i wyceny

Przepływ na stronie: przy wyświetleniu formularza `GET leads/config/` (token + konfiguracja), wysłanie `POST leads/` jako `multipart/form-data` (`fetch` z `FormData`, bez nagłówków własnych — bez preflightu CORS). Walidacja, zapis, obróbka zdjęć i e-maile — te same co w formularzu HTML fabostore; lead trafia do fabo przez [API_FABO.md §3](API_FABO.md).

### `GET leads/config/?lang=…`

```json
{
  "form_token": "…",
  "min_fill_seconds": 3,
  "token_max_age_seconds": 86400,
  "scan_available": true,
  "default_country": "Polska",
  "max_photos": 10,
  "max_photo_mb": 15,
  "photo_extensions": ["heic", "heif", "jpeg", "jpg", "png", "webp"],
  "materials": [{"slug": "vendeck", "name": "VENDECK", "description": "…"}, …],
  "map": {"tile_url": "https://tile.openstreetmap.org/{z}/{x}/{y}.png", "attribution": "…", "center": [52.07, 19.48], "zoom": 6}
}
```

- `form_token` — podpisany czas pobrania formularza; ważny `token_max_age_seconds`. Po wygaśnięciu strona pobiera nowy (np. przy błędzie `form_token`).
- `scan_available` — skanowanie oferujemy tylko w PL (claim C008): w EN formularz bez sekcji adresu i mapy; `default_country` puste.
- `materials` — wybór materiału (`material`), VENDECK pierwszy; pusta wartość = „doradźcie”.
- `map.attribution` zawiera HTML (link OSM).

### `POST leads/?lang=…` (multipart)

| Pole | Wymagane | Opis |
|---|---|---|
| `form_token` | tak | z `leads/config/` |
| `website` | — | honeypot: ukryte pole, zawsze puste |
| `full_name` | tak | imię i nazwisko (dzielone po pierwszej spacji) |
| `email`, `phone` | jedno z nich | |
| `boat_model` | albo marka/model tekstem | `id` modelu z katalogu |
| `boat_brand_name`, `boat_model_name` | albo `boat_model` | łódź spoza katalogu |
| `deck` | — | `id` pokładu („chcę taki pokład”); ignorowany, gdy nie pasuje do `boat_model` |
| `material` | — | slug z `materials` |
| `street`, `postal_code`, `city`, `country` | — | adres w całości albo wcale; adres lub pinezka → `kind: scan`, inaczej `quote` |
| `latitude`, `longitude` | — | tylko w parze |
| `location_source` | — | `gps` / `pin` (puste przy współrzędnych → `pin`) |
| `location_accuracy_m` | — | dokładność GPS w metrach |
| `notes` | — | uwagi |
| `photos` | — | wiele plików, maks. `max_photos`, każdy do `max_photo_mb`; format sprawdzany po zawartości (JPEG, PNG, WebP, HEIC) |
| `consent_rodo` | tak | `on` |

Język leada (e-mail potwierdzający) = `lang`.

| Kod | Treść | Znaczenie |
|---|---|---|
| `201` | `{"ok": true, "kind": "scan" \| "quote", "has_email": true}` | przyjęte (także cicho odrzucony bot — patrz niżej) |
| `400` | `{"pole": ["komunikat"], "non_field_errors": [...]}` | błędy pól w języku `lang`; `form_token` → odśwież token |
| `403` | `{"detail": "…"}` | brak lub niedozwolony nagłówek `Origin` |
| `429` | `{"detail": "…"}` + `Retry-After` | limit z IP (`LEAD_RATE_LIMIT_COUNT` na `LEAD_RATE_LIMIT_WINDOW_SECONDS`) albo limit globalny (`LEAD_GLOBAL_LIMIT_PER_HOUR`); albo ogólny limit API (`PUBLIC_API_THROTTLE_RATE`) |

**Antyspam** (bez captchy, decyzja 2026-12-09):
- wypełniony honeypot albo wysłanie szybciej niż `min_fill_seconds` od pobrania tokenu → `201` bez zapisu (bot nie wie, że odpadł); takie próby liczą się do limitu z IP,
- token podpisany kluczem serwera — nie da się go podrobić ani „postarzyć”,
- limit globalny: po przekroczeniu `429` dla wszystkich do końca godziny i jeden e-mail do `LEAD_NOTIFY_EMAILS`,
- `Origin` musi być na liście `CORS_ALLOWED_ORIGINS` (filtr dla przeglądarek; skrypt może go podrobić — dlatego reszta warstw).
