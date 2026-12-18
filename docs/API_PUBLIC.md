# Publiczne API fabostore dla vendeck.com

Od 2026-12-14 publiczne (bez klucza) jest tylko to, co musi wołać przeglądarka odwiedzającego: **formularz skanowania i wyceny (leady)**. Katalog pokładów i wyszukiwarka nie są już w tym API: katalog jest dostępny tylko dla buildu strony, z kluczem — [API_BUILD.md](API_BUILD.md); wyszukiwarka działa na statycznym indeksie wygenerowanym przy buildzie (bez zapytań do fabostore). Plan całości: [PLAN_API_PUBLIC.md](PLAN_API_PUBLIC.md). API dla fabo: [API_FABO.md](API_FABO.md).

Stan zgodny z kodem: `app/apps/api/public_lead_views.py`.

## 1. Zasady ogólne

| | |
|---|---|
| Adres bazowy | `https://api.vendeck.com/api/public/v1/` (DEV: `http://localhost:8200/api/public/v1/`) |
| Uwierzytelnianie | brak (bez klucza, bez sesji i ciasteczek) |
| Endpointy | `GET leads/config/`, `POST leads/` — nic więcej (dawne `search/`, `brands/…`, `catalog/` zwracają `404`) |
| Język | `?lang=pl` (domyślnie), `en`, `de` lub `cs`; inny → `400 {"lang": [...]}`. Nagłówek `Content-Language` |
| CORS | `Access-Control-Allow-Origin` tylko dla `CORS_ALLOWED_ORIGINS` (domyślnie `https://vendeck.com`, `https://www.vendeck.com`; w DEV też `http://localhost:8080`) |
| Limit | `PUBLIC_API_THROTTLE_RATE` z jednego IP (domyślnie 120/min); po przekroczeniu `429` + `Retry-After` |
| Cache | wszystkie odpowiedzi `no-store` (konfiguracja formularza, `POST`, błędy) |
| Błędy | `404 {"detail": "…"}` (komunikat w języku `lang`), `405` dla niedozwolonych metod |
| Schemat OpenAPI | `/api/docs/` (tag `public`) — po zalogowaniu jako admin |

Pole `boat_model` i `deck` w leadzie to `id` modelu / pokładu z katalogu (`id` w odpowiedzi [API_BUILD.md](API_BUILD.md), trafia na stronę przy buildzie).

## 2. Leady: formularz skanowania i wyceny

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
- `products` — produkty do zamówienia (`product`): `slug`, `name` (w języku `lang`), `asks_boat` (tylko folia na szablony: formularz pokazuje opcjonalny „Model łodzi”). Aktualnie: `template-foil`, `primer-3m`, `solve`, `flat-fenders` (produkty historyczne). **Wdrożone w kodzie (T091), niewdrożone na produkcji:** lista nie jest już zamknięta — strona może zamawiać dowolny produkt ze swojego `products.yaml` (patrz „Zamówienie produktu”); `products` w `config` zawiera tylko produkty historyczne.
- `map.attribution` zawiera HTML (link OSM).
- `topics` — tematy formularza: `[{"slug": "general"}, {"slug": "sheets", "required": [...], "optional": [...]}, {"slug": "shipyard", …}, {"slug": "contact", …}]`. Listy pól pochodzą z formularzy serwera (bez honeypota `website`; „e-mail lub telefon” to osobna reguła). Strona pokazuje tylko sekcje danego tematu; `general` ma pola z opisu niżej.

### `POST leads/?lang=…` (multipart)

Jeden endpoint, dwa formularze: **skanowanie/wycena** (tabela niżej) i **zamówienie produktu** (po polu `product`, patrz dalej).

| Pole | Wymagane | Opis |
|---|---|---|
| `form_token` | tak | z `leads/config/` |
| `website` | — | honeypot: ukryte pole, zawsze puste |
| `full_name` | tak | imię i nazwisko (dzielone po pierwszej spacji) |
| `email`, `phone` | jedno z nich | |
| `boat_model` | albo marka/model tekstem | `id` modelu z katalogu (patrz [API_BUILD.md](API_BUILD.md)) |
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

> **Wdrożone w kodzie fabostore, niewdrożone na produkcji (T085; czeka na fabo i deploy; T084–T088; plan: `06_strona-www/2026-12-17_strona_plan-formularz-kontekstowy.md` w repo marki).** Nieznany `topic` → `400 {"topic": [...]}`. Zgłoszenie dostaje opcjonalne pole `topic` (`general` domyślnie, `sheets`, `shipyard`, `contact`). `kind` zostaje etapem procesu, `topic` mówi, czego dotyczy zapytanie. Bez `topic` (albo `general`) formularz działa jak dotąd; `product` nadal wygrywa i daje `kind: order`.

**Temat `sheets` (arkusze pianki)** — walidowany osobnym formularzem, `kind: quote`. Bez łodzi, materiału, mapy i zdjęć. Adres jest adresem **dostawy** i nie zmienia `kind` na `scan`.

| Pole | Wymagane | Opis |
|---|---|---|
| `form_token`, `website`, `full_name`, `consent_rodo` | jak wyżej | |
| `topic` | tak | `sheets` |
| `company_name` | tak | nazwa firmy, ≤120 znaków |
| `email`, `phone` | jedno z nich | |
| `sheet_color` | tak | połączenie kolorów wg listy strony (np. `52/01`), do 80 znaków; wartość `advise` (bez względu na wielkość liter) = „doradźcie mi”. API nie waliduje wartości względem listy (listę kolorów prowadzi strona) |
| `quantity` | tak | liczba arkuszy, liczba całkowita 1–999 |
| `country` | tak | kraj dostawy |
| `city`, `postal_code` | — | miejscowość i kod dostawy; `street` zignorowane |
| `notes` | — | uwagi |

**Temat `shipyard` (stocznia)** — `kind: quote`, bez mapy i zdjęć łodzi.

| Pole | Wymagane | Opis |
|---|---|---|
| `form_token`, `website`, `full_name`, `consent_rodo` | jak wyżej | |
| `topic` | tak | `shipyard` |
| `company_name` | tak | nazwa stoczni, ≤120 znaków |
| `email`, `phone` | jedno z nich | |
| `country` | tak | kraj |
| `boat_models` | tak | modele łodzi i szacowane ilości w roku, tekst do 2000 znaków |
| `drawings` | — | pliki DXF/DWG/PDF **nie są przyjmowane w etapie 1** (decyzja 2026-12-17); stocznia opisuje modele tekstem, rysunki wysyła mailem po pierwszym kontakcie |
| `notes` | — | uwagi |

**Temat `contact` (formularz kontaktowy ze strony Kontakt)** — **wdrożone w kodzie fabostore (T095), niewdrożone na produkcji; czeka na fabo (T096) i deploy (T098).** `kind: quote`. Zwykła wiadomość: bez łodzi, materiału, firmy, adresu, mapy i zdjęć. Treść wiadomości trafia do `notes` (osobnego pola nie ma). Maile jak przy pozostałych tematach (potwierdzenie dla klienta, powiadomienie dla zespołu).

| Pole | Wymagane | Opis |
|---|---|---|
| `form_token`, `website`, `full_name`, `consent_rodo` | jak wyżej | |
| `topic` | tak | `contact` |
| `email`, `phone` | jedno z nich | |
| `notes` | tak | treść wiadomości (wymagana, w odróżnieniu od innych tematów); do 2000 znaków |

Pola spoza tabeli (łódź, adres, `company_name`, `quantity`, `photos` itd.) są ignorowane.

Zgodność wstecz: dla `sheets` i `shipyard` serwer dopisuje do `notes` czytelne podsumowanie (firma, kolor, ilość, dostawa albo modele), żeby fabo bez obsługi nowych pól nie straciło danych po `ack`.

**Zamówienie produktu** (od 2026-12-17): gdy wysyłasz pole `product`, lead jest walidowany osobnym formularzem i ma `kind: order`. Bez łodzi, mapy i materiału. Rysunek, szkic lub zdjęcie (`photos`) są opcjonalne, z tymi samymi limitami co przy zdjęciach łodzi (`max_photos`, `max_photo_mb`, format sprawdzany po zawartości).

| Pole | Wymagane | Opis |
|---|---|---|
| `form_token`, `website`, `full_name`, `consent_rodo` | jak wyżej | |
| `email`, `phone` | jedno z nich | |
| `product` | tak | slug produktu: małe litery, cyfry i myślniki (`^[a-z0-9]+(-[a-z0-9]+)*$`), do 40 znaków. Produkty historyczne (`products` w `config`) — jak dotąd; inne slugi **wdrożone w kodzie (T091), niewdrożone na produkcji** — wymagają `product_name` |
| `product_name` | tak dla slugów spoza `products` | **Wdrożone w kodzie fabostore (T091), niewdrożone na produkcji; czeka na fabo (REQ-W053).** Nazwa produktu po polsku (≤120 znaków), dla zespołu; strona wysyła zawsze polską nazwę. Dla produktów historycznych ignorowane (serwer ma własną) |
| `product_variant` | — | **Wdrożone w kodzie fabostore (T091), niewdrożone na produkcji; czeka na fabo (REQ-W053).** Wybrany wariant, np. długość miarki albo wymiar maty (≤120 znaków) |
| `quantity` | tak | liczba całkowita 1–999 |
| `street`, `postal_code`, `city`, `country` | tak, wszystkie | adres dostawy |
| `boat_model_name` | — | tylko przy `template-foil` (opcjonalnie); dla pozostałych produktów ignorowane |
| `notes` | — | uwagi |

Wynik `201`: `{"ok": true, "kind": "order", "has_email": …}`. Klient dostaje potwierdzenie (bez ceny i terminu), zespół — powiadomienie z produktem (nazwa i wariant) i ilością.

Serwer nie sprawdza, czy produkt spoza `products` istnieje: źródłem prawdy o ofercie jest strona, a zamówienie nie niesie ceny ani zobowiązania (zespół potwierdza każde ręcznie). Ochrona: format sluga, limity długości, honeypot, minimalny czas i limit zgłoszeń z IP. Zgodność wstecz: dla produktów spoza `products` serwer dopisuje do `notes` linię `[Produkt] nazwa — wariant`, żeby fabo bez nowych pól nie straciło informacji po `ack`.

| Kod | Treść | Znaczenie |
|---|---|---|
| `201` | `{"ok": true, "kind": "scan" \| "quote" \| "order", "topic": "general" \| "sheets" \| "shipyard" \| "contact", "has_email": true}` (`topic` — planowane) | przyjęte (także cicho odrzucony bot — patrz niżej) |
| `400` | `{"pole": ["komunikat"], "non_field_errors": [...]}` | błędy pól w języku `lang`; `form_token` → odśwież token |
| `403` | `{"detail": "…"}` | brak lub niedozwolony nagłówek `Origin` |
| `429` | `{"detail": "…"}` + `Retry-After` | limit z IP (`LEAD_RATE_LIMIT_COUNT` na `LEAD_RATE_LIMIT_WINDOW_SECONDS`) albo limit globalny (`LEAD_GLOBAL_LIMIT_PER_HOUR`); albo ogólny limit API (`PUBLIC_API_THROTTLE_RATE`) |

**Antyspam** (bez captchy, decyzja 2026-12-09):
- wypełniony honeypot albo wysłanie szybciej niż `min_fill_seconds` od pobrania tokenu → `201` bez zapisu (bot nie wie, że odpadł); takie próby liczą się do limitu z IP,
- token podpisany kluczem serwera — nie da się go podrobić ani „postarzyć”,
- limit globalny: po przekroczeniu `429` dla wszystkich do końca godziny i jeden e-mail do `LEAD_NOTIFY_EMAILS`,
- `Origin` musi być na liście `CORS_ALLOWED_ORIGINS` (filtr dla przeglądarek; skrypt może go podrobić — dlatego reszta warstw).
