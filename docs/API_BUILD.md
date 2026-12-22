# API buildu fabostore dla vendeck.com

Cały katalog pokładów jednym żądaniem na język. Woła je **wyłącznie build strony vendeck.com** (Node, `npm run build` / `npm run sync`): z odpowiedzi powstają statyczne strony marek i modeli oraz indeks wyszukiwarki. Strona po wdrożeniu nie łączy się z tym API. Decyzja: 2026-12-14 (wcześniej `catalog/` był publiczny razem z wyszukiwarką). Plan całości: [PLAN_API_PUBLIC.md](PLAN_API_PUBLIC.md). API dla fabo: [API_FABO.md](API_FABO.md). Publiczne API (tylko leady): [API_PUBLIC.md](API_PUBLIC.md).

Stan zgodny z kodem: `app/apps/api/build_*.py`, `app/apps/api/models.py` (`BuildAPIKey`), zapytania `app/apps/catalog/queries.py`.

## 1. Zasady ogólne

| | |
|---|---|
| Adres bazowy | `https://api.vendeck.com/api/build/v1/` (DEV: `http://localhost:8200/api/build/v1/`) |
| Uwierzytelnianie | nagłówek `Authorization: Api-Key <klucz>` z kluczem **buildu** (`BuildAPIKey`). Klucz fabo (`APIKey`) tu nie działa, a klucz buildu nie działa w `/api/v1/` ani w leadach. Brak lub zły klucz → `403` |
| Metody | tylko `GET` (inne → `405`) |
| Język | `?lang=pl` (domyślnie), `en`, `de` lub `cs`; inny → `400 {"lang": [...]}`. Brak tłumaczenia EN → tekst PL; brak DE/CS → EN, potem PL. Nagłówek `Content-Language` |
| CORS | brak — API woła Node, nie przeglądarka |
| Limit | `BUILD_API_THROTTLE_RATE` (domyślnie 60/min); po przekroczeniu `429` + `Retry-After` |
| Cache | `Cache-Control: private, max-age=300` + `ETag`; `If-None-Match` → `304` |
| Grafiki | bezwzględne URL-e (`/media/…`), publiczne (leżą też na stronie po wdrożeniu); grafiki wzorów to raster z deformacją z fabo (norma `deck-drawing-protection`) |
| Schemat OpenAPI | `/api/docs/` (tag `build`) — po zalogowaniu jako admin |

**Klucz buildu** zakłada admin fabostore: panel admina → *Klucze API buildu strony* → *Add*. Klucz jest pokazany tylko raz; w bazie zostaje jego hash. Na stronie trafia do `.env` jako `FABOSTORE_BUILD_KEY`. Unieważnienie: pole *Revoked* w adminie.

Widoczność jak na stronach katalogu ([API_FABO.md §2.3](API_FABO.md)): tylko opublikowane marki, modele z co najmniej jednym widocznym pokładem i pokłady z opublikowanym wariantem. Odpowiedzi nie zawierają `external_id`, flag publikacji ani dat z fabo.

## 2. Obiekty

**Model łodzi — skrót** (`BoatModelSummary`; w katalogu każdy model ma te pola oraz pola ze szczegółów):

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
      "color_maps": [{"pattern": "P3", "image": "https://api.vendeck.com/media/…webp"}],
      "realization_images": ["https://api.vendeck.com/media/…jpg"]
    }
  ]
}
```

`id` pokładu — pole `deck` formularza leada. `top_color` / `bottom_color` — `null`, gdy fabo nie wysłało koloru; `image` — `null`, gdy wariant nie ma grafiki wzoru.

`color_maps` — mapy kolorów do podmiany koloru w przeglądarce, najwyżej jedna na wzór i tylko dla wzorów opublikowanych wariantów; `[]`, gdy brak. To plik techniczny (czerwono-zielony), nie do pokazania wprost. Plik jest bezstratny i taki ma zostać: build nie może go kompresować stratnie ani przeliczać kolorów. Wzór na piksel: [API_FABO.md §2.7](API_FABO.md).

**Materiał alternatywny** (`Material`, lista statyczna w fabostore — informacja o usłudze, nie katalog z fabo):

```json
{"slug": "esthec", "name": "Esthec", "maker": "", "description": "…", "url": ""}
```

Slugi: `esthec`, `sikafloor`, `teak`, `evadek`. `name` i `description` w języku `lang`.

## 3. Endpoint

### `GET catalog/?lang=…` — cały katalog

```json
{
  "brands": [{"name": "…", "slug": "…", "logo": null, "models": [BoatModelDetail, …]}],
  "materials": [Material, …]
}
```

Jedno żądanie na język (`?lang=pl|en|de|cs`). Kolejność: marki i modele alfabetycznie, pokłady i warianty wg `position` z fabo. Zmianę katalogu build wykrywa po treści odpowiedzi (hash) — pole `updated_at` nie istnieje, bo usunięcia wariantów nie zostawiają daty.

## 4. Adresy (slugi)

Slugi marek i modeli powstają z nazw w fabo. **Zmiana nazwy w fabo zmienia slug**, więc i adres statycznej strony na vendeck.com (stary adres → 404 po przebudowie). Slug modelu jest unikalny w ramach marki.

