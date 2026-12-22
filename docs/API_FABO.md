# API fabostore dla fabo

Dokumentacja integracji: zasilanie i aktualizacja katalogu łodzi oraz pobieranie i kasowanie leadów (skanowanie i wycena).
Stan zgodny z kodem fabostore (`app/apps/api/`). Zadania po stronie fabo: [DO_ZROBIENIA_W_FABO.md](DO_ZROBIENIA_W_FABO.md).

## 1. Zasady ogólne

| | |
|---|---|
| Kierunek | zawsze **fabo → fabostore** (fabo stoi w LAN; fabostore nigdy nie łączy się do fabo) |
| Adres bazowy | `https://api.vendeck.com/api/v1/` (DEV: `http://localhost:8200/api/v1/`) |
| Format | JSON (`Content-Type: application/json`); upload grafik: `multipart/form-data` |
| Uwierzytelnianie | nagłówek `Authorization: Api-Key <klucz>` w **każdym** żądaniu |
| Limit żądań | 600/min (env `API_THROTTLE_RATE`); po przekroczeniu `429` z nagłówkiem `Retry-After` |
| Strefa czasowa | daty w ISO 8601 z przesunięciem (np. `2026-12-02T14:38:45+01:00`) |
| Schemat OpenAPI | `/api/docs/` (Swagger) i `/api/schema/` — tylko po zalogowaniu jako admin fabostore |

**Klucz API** zakłada admin fabostore: panel admina → *API Key permissions* → *Add*. Klucz jest pokazany tylko raz; w fabostore przechowywany jest wyłącznie jego hash. Ten sam klucz obsługuje katalog i leady.

**Język komunikatów błędów** zależy od nagłówka `Accept-Language` (domyślnie PL). Komunikaty są dla ludzi (do logów), a logika klienta powinna opierać się na kodach HTTP.

### Kody odpowiedzi

| Kod | Znaczenie | Co zrobić w fabo |
|---|---|---|
| `200` | zaktualizowano / OK | — |
| `201` | utworzono | — |
| `204` | wykonano, bez treści | — |
| `400` | błąd walidacji: `{"pole": ["komunikat", …]}` lub `{"detail": "…"}` | błąd danych — nie ponawiać, zalogować |
| `403` | brak lub zły klucz API: `{"detail": "…"}` | sprawdzić konfigurację klucza |
| `404` | nie znaleziono: `{"detail": "…"}` | patrz opis endpointu |
| `409` | konflikt danych: `{"detail": "…"}` (katalog: brak rodzica; ack: niezgodne zdjęcia) | patrz opis endpointu |
| `429` | limit żądań | ponowić po `Retry-After` |
| `5xx` / timeout | błąd serwera / sieci | ponowić z backoffem (wszystkie operacje są idempotentne) |

### Identyfikatory

- `external_id` to **ID obiektu w fabo** (marki, modelu, pokładu, grafiki) wysyłane jako tekst, maks. 64 znaki. Jest częścią URL, więc powinno zawierać tylko znaki bezpieczne w ścieżce (np. liczba albo `[A-Za-z0-9_-]`). Musi być stałe: zmiana ID oznacza dla fabostore nowy obiekt.
- `public_id` to UUID leada nadany przez fabostore.
- `photo_id` to liczbowe ID zdjęcia leada nadane przez fabostore.

---

## 2. Katalog łodzi (fabo wypycha dane)

### 2.1 Model danych i kolejność

```
Marka łodzi (boat-brand) → Model łodzi (boat-model) → Pokład (deck) + Warianty (variants, w treści PUT pokładu) → Grafiki pokładu (images)
```

Pokład = jeden produkt (rysunek) z fabo. Wariant = konfiguracja pokładu w zapisie marki: kolory pianki, wzór i styl frezowania (np. `VENDECK · Teak (03) / Black (01) · P3 · S2`). Grafika wzoru (`pattern_render`) należy do wariantu, zdjęcie realizacji (`realization`) do całego pokładu.

Rodzic musi istnieć przed dzieckiem. Model z nieznaną marką albo pokład z nieznanym modelem daje `409`. Grafika dla nieznanego pokładu albo nieznanego wariantu też daje `409`.

### 2.2 Semantyka

- **`PUT` = pełny stan obiektu (upsert), a nie częściowa aktualizacja.** Pominięte pole opcjonalne dostaje wartość domyślną. Przykład: PUT pokładu bez `description_en` czyści opis EN, a PUT bez `is_published` ustawia `true`. Zawsze wysyłaj komplet pól.
- PUT jest idempotentny: ponowienie z tymi samymi danymi zwraca `200` i nic nie zmienia.
- **`DELETE` marki, modelu lub pokładu = ukrycie** (`is_published=false`), bez kasowania danych. Ponowny `PUT` z `is_published: true` przywraca widoczność. DELETE nieistniejącego obiektu też zwraca `204`.
- **`DELETE` grafiki = fizyczne usunięcie** rekordu i pliku.
- **Warianty to pełny stan w PUT pokładu:** wariant nieobecny na liście `variants` jest usuwany razem ze swoimi grafikami wzoru. Pominięcie `variants` = pusta lista.
- Nazwa → slug w URL strony. Zmiana nazwy marki lub modelu zmienia adres jego strony na vendeck.com (po przebudowie strony stary adres zwróci 404).
- Pola tłumaczone: `*_pl` i `*_en`. Puste EN oznacza, że strona EN pokazuje tekst PL. Nazwy marek i modeli nie są tłumaczone.

### 2.3 Kiedy coś jest widoczne na stronie

- **Pokład:** `is_published=true`, co najmniej jeden wariant `is_published=true`, a jego model i marka też widoczne.
- **Model łodzi:** `is_published=true`, marka `is_published=true` i **co najmniej jeden opublikowany pokład**. Model bez pokładów nie pojawia się w katalogu ani w wyszukiwarce.
- **Marka:** `is_published=true` i co najmniej jeden widoczny model.

Ukrycie marki ukrywa więc całą jej gałąź, bez zmiany flag modeli i pokładów.

### 2.4 Marka łodzi

`PUT /api/v1/boat-brands/{external_id}/`

| Pole | Typ | Wymagane | Opis |
|---|---|---|---|
| `name` | string ≤120 | tak | nazwa marki |
| `is_published` | bool | nie (`true`) | widoczność |

```json
{"name": "Bayliner", "is_published": true}
```

Odpowiedź `201` (nowa) / `200` (aktualizacja):
```json
{"external_id": "12", "created": true, "skipped": false}
```

`DELETE /api/v1/boat-brands/{external_id}/` → `204` (ukrycie).

> Logo marki nie jest przesyłane przez API — na razie można je dodać w adminie fabostore.

### 2.5 Model łodzi

`PUT /api/v1/boat-models/{external_id}/`

| Pole | Typ | Wymagane | Opis |
|---|---|---|---|
| `brand_external_id` | string ≤64 | tak | ID marki w fabo (musi już istnieć w fabostore) |
| `name` | string ≤160 | tak | nazwa modelu, np. `742 Cuddy` |
| `year_from` | int 1900–2100 \| null | nie | rok produkcji od |
| `year_to` | int 1900–2100 \| null | nie | rok produkcji do |
| `description_pl` | string | nie (`""`) | opis PL |
| `description_en` | string | nie (`""`) | opis EN |
| `is_published` | bool | nie (`true`) | widoczność |

```json
{
  "brand_external_id": "12",
  "name": "742 Cuddy",
  "year_from": 2014,
  "year_to": null,
  "description_pl": "Kabinowa łódź motorowa…",
  "description_en": "",
  "is_published": true
}
```

Odpowiedzi: `201`/`200` jak wyżej. `409 {"detail": "Nieznana marka łodzi: 12"}` oznacza, że najpierw trzeba wysłać markę.

Model można przenieść do innej marki, wysyłając inne `brand_external_id`.

`DELETE /api/v1/boat-models/{external_id}/` → `204` (ukrycie).

### 2.6 Pokład

`PUT /api/v1/decks/{external_id}/`

| Pole | Typ | Wymagane | Opis |
|---|---|---|---|
| `boat_model_external_id` | string ≤64 | tak | ID modelu łodzi w fabo (musi już istnieć) |
| `name_pl` | string ≤200, niepuste | tak | nazwa PL |
| `name_en` | string ≤200 | nie (`""`) | nazwa EN |
| `description_pl` | string | nie | opis PL |
| `description_en` | string | nie | opis EN |
| `position` | int ≥0 | nie (`0`) | kolejność na stronie modelu (rosnąco) |
| `is_published` | bool | nie (`true`) | widoczność |
| `updated_at` | datetime ISO \| null | nie, **zalecane** | czas ostatniej zmiany pokładu lub jego wariantów w fabo |
| `variants` | lista | nie (`[]`) | **pełna lista** wariantów (patrz niżej); `external_id` nie mogą się powtarzać |

Wariant (element `variants`):

| Pole | Typ | Wymagane | Opis |
|---|---|---|---|
| `external_id` | string ≤64 | tak | ID wariantu w fabo, stałe |
| `deck_brand` | `vendeck` \| `evadek` | tak | marka materiału pokładu (innych wartości API nie przyjmuje) |
| `top_color_code` | string ≤8 | nie | kod koloru wierzchniego, np. `03` |
| `top_color_name` | string ≤60 | nie | nazwa koloru wierzchniego, np. `Teak` |
| `top_color_hex` | `#rrggbb` lub `""` | nie | kolor wierzchni (próbka) |
| `bottom_color_code` | string ≤8 | nie | kod koloru spodniego, np. `01` |
| `bottom_color_name` | string ≤60 | nie | nazwa koloru spodniego, np. `Black` |
| `bottom_color_hex` | `#rrggbb` lub `""` | nie | kolor spodni (próbka) |
| `pattern` | string ≤120 | nie | wzór, np. `P3` |
| `style` | string ≤120 | nie | styl frezowania, np. `S2` |
| `position` | int ≥0 | nie (`0`) | kolejność wariantów (rosnąco) |
| `is_published` | bool | nie (`true`) | widoczność wariantu |

```json
{
  "boat_model_external_id": "345",
  "name_pl": "742 Cuddy kokpit",
  "name_en": "",
  "description_pl": "",
  "description_en": "",
  "position": 0,
  "is_published": true,
  "updated_at": "2026-12-01T10:00:00+01:00",
  "variants": [
    {
      "external_id": "77",
      "deck_brand": "vendeck",
      "top_color_code": "03", "top_color_name": "Teak", "top_color_hex": "#876345",
      "bottom_color_code": "01", "bottom_color_name": "Black", "bottom_color_hex": "#232320",
      "pattern": "P3",
      "style": "S2",
      "position": 0,
      "is_published": true
    }
  ]
}
```

Strona pokazuje wariant jako „Kolor: Teak (03) / Black (01)”, „Wzór: P3”, „Styl: S2”; filtr „Marka pokładu” działa po markach opublikowanych wariantów.

Odpowiedzi:
- `201` / `200`: `{"external_id": "…", "created": …, "skipped": false}`
- `200` z `"skipped": true` oznacza, że wysłane `updated_at` jest **starsze** niż zapisane i nic nie zmieniono (także warianty). To chroni przed ponowieniami tasków w złej kolejności. Fabo traktuje to jak sukces.
- `409 {"detail": "Nieznany model łodzi: 345"}`: najpierw trzeba wysłać model.
- `400`: walidacja, np. `{"variants": [{"top_color_hex": ["Ta wartość nie pasuje do wymaganego wzorca."]}]}` albo marka spoza `vendeck`/`evadek`.

`DELETE /api/v1/decks/{external_id}/` → `204` (ukrycie; grafiki zostają).

### 2.7 Grafiki pokładu

`PUT /api/v1/decks/{deck_external_id}/images/{image_external_id}/` — `multipart/form-data`

| Pole | Typ | Wymagane | Opis |
|---|---|---|---|
| `file` | plik obrazu | tak | JPEG / PNG / WebP (walidowany przez Pillow) |
| `kind` | `pattern_render` \| `realization` \| `color_map` | nie (`pattern_render`) | przekoszona grafika wzoru, zdjęcie realizacji albo mapa kolorów |
| `variant_external_id` | string ≤64 | dla `pattern_render` | wariant, którego wzór przedstawia grafika; dla pozostałych musi być puste |
| `pattern` | string ≤120 | dla `color_map` | wzór mapy, dokładnie jak `pattern` wariantu, np. `P3`; dla pozostałych musi być puste |
| `position` | int ≥0 | nie (`0`) | kolejność (rosnąco) |

- Ponowny PUT tego samego `image_external_id` **podmienia plik**, a stary jest usuwany.
- fabostore nie przetwarza grafik katalogu: zapisuje plik tak, jak przyszedł. Wysyłaj więc gotowe pliki o rozsądnym rozmiarze (np. JPEG/WebP, dłuższy bok ok. 2000 px).
- Limit wielkości żądania (Caddy): 160 MB.
- Grafiki są publiczne (katalog jest publiczny).

- Grafika wzoru jest usuwana automatycznie razem z wariantem (gdy wariant zniknie z listy `variants`).

**Mapa kolorów (`color_map`)** — jeden render na pokład × wzór, z którego vendeck.com składa wizualizację w dowolnym kolorze:
- Ten sam render co grafika wzoru (deformacja, perspektywa, raster), ale z wierzchem `#FF0000` i dnem fugi `#00FF00`. Strona liczy piksel: `(R−B)/255 · wierzch + (G−B)/255 · fuga + B`.
- Plik **bezstratny**: PNG albo WebP lossless. JPEG i stratny WebP dostają `400`, bo kompresja przekłamuje kolory.
- Pokład ma najwyżej jedną mapę danego wzoru: nowa z innym `image_external_id` zastępuje starą.
- Mapa nie jest usuwana razem z wariantem. Gdy znika ostatni wariant z tym wzorem, fabo wysyła DELETE; do tego czasu API buildu jej nie zwraca.

Odpowiedzi: `201`/`200` (`external_id` = ID grafiki); `409` przy nieznanym pokładzie lub wariancie (najpierw wyślij PUT pokładu); `400` gdy plik nie jest obrazem albo `variant_external_id` / `pattern` nie pasuje do `kind`, albo mapa kolorów nie jest bezstratna.

`DELETE /api/v1/decks/{deck_external_id}/images/{image_external_id}/` → `204` (usunięcie; także gdy nie istnieje).

### 2.8 Pełna synchronizacja (pierwsze zasilenie)

`POST /api/v1/catalog/bulk/`

```json
{
  "brands": [{"external_id": "12", "name": "Bayliner", "is_published": true}],
  "models": [{"external_id": "345", "brand_external_id": "12", "name": "742 Cuddy", "year_from": 2014}],
  "decks":  [{"external_id": "901", "boat_model_external_id": "345", "name_pl": "742 Cuddy kokpit", "updated_at": "2026-12-01T10:00:00+01:00",
              "variants": [{"external_id": "77", "deck_brand": "vendeck", "pattern": "P3"}]}]
}
```

Każdy element ma te same pola co odpowiedni PUT oraz `external_id` (pokład razem z `variants`). Klucze `brands`, `models` i `decks` są opcjonalne.

- Kolejność przetwarzania to marki → modele → pokłady, więc w jednej paczce można wysłać całą gałąź.
- **Wszystko albo nic:** jeden błąd (`400` walidacji albo `409`, np. `{"detail": "Nieznany model łodzi: zzz"}`) wycofuje całą paczkę.
- **Bez grafik.** Grafiki wysyła się potem osobno przez PUT z pkt 2.7.
- **Nie ukrywa brakujących obiektów.** Obiekt nieobecny w paczce zostaje bez zmian. Żeby coś ukryć, wyślij go z `is_published: false` albo użyj DELETE.
- Limit treści JSON wynosi **10 MB**. Większy katalog trzeba wysłać w kilku paczkach, każdą z kompletem rodziców albo po wcześniejszym wysłaniu marek i modeli.

Odpowiedź `200`:
```json
{
  "brands": {"created": 1, "updated": 0},
  "models": {"created": 1, "updated": 0},
  "decks":  {"created": 1, "updated": 0, "skipped": 0}
}
```

### 2.9 Zalecany przepływ w fabo

1. **Start:** `fabostore_full_sync` wysyła marki, modele i pokłady paczkami przez `bulk`, a potem wszystkie grafiki przez PUT.
2. **Na bieżąco:** po zapisie obiektu w fabo (`transaction.on_commit`) task Celery wysyła PUT z pełnym stanem. Pokład zawsze z kompletem `variants` i `updated_at`; grafiki wzoru dopiero po PUT pokładu (wariant musi istnieć).
3. **Usunięcie lub wycofanie w fabo:** DELETE (marka, model, pokład = ukrycie; grafika = usunięcie).
4. **Błędy:**
   - `409` przy modelu, pokładzie lub grafice: wyślij najpierw rodzica (dla grafiki — PUT pokładu) i ponów.
   - `5xx`, `429` i błędy sieci: ponawiaj z backoffem.
   - `400`: zaloguj i nie ponawiaj.

---

## 3. Leady: skanowanie i wycena (fabo pobiera dane)

### 3.1 Cykl życia leada

```
klient wysyła formularz
  → fabostore obrabia zdjęcia (JPEG, maks. 2560 px, bez EXIF/GPS) — zwykle kilka sekund
  → lead widoczny w API (status "new")
  → fabo pobiera lead + zdjęcia i zapisuje u siebie
  → fabo wysyła ack z listą ID zdjęć
  → fabostore NIEODWRACALNIE usuwa lead i zdjęcia (zostaje tylko ślad: public_id + powód, bez danych osobowych)
```

- Lead w trakcie obróbki zdjęć jest niewidoczny: lista go nie zwraca, a szczegóły, zdjęcia i ack dają `404`.
- Niepobrany lead jest usuwany automatycznie po **3 latach** (env `PRIVACY_LEAD_RETENTION_YEARS`).
- Status `rejected` nadaje ręcznie admin fabostore (np. spam). Takie leady nie są zwracane przy domyślnym `status=new`.
- Rodzaj leada (`kind`) wynika z wypełnienia formularza, klient go nie wybiera: pole `product` → `order` (zamówienie produktu), adres **lub** pinezka/GPS → `scan`, brak obu → `quote` (samo zapytanie o wycenę). Formularz działa w PL, EN, DE i CS; skanowanie poza Polską nie jest aktywnie komunikowane, ale lead `scan` może przyjść z dowolnego kraju (`country`).

- **Temat zgłoszenia (`topic`) — planowane, niewdrożone (T084–T088).** `kind` mówi, na jakim etapie jest zgłoszenie (skanowanie, wycena, zamówienie), a `topic` — czego dotyczy: `general` (dotychczasowe wyceny i skanowania, także `order`), `sheets` (arkusze pianki), `shipyard` (stocznia), `contact` (zwykła wiadomość z formularza kontaktowego; wdrożone w kodzie fabostore, T095). `sheets`, `shipyard` i `contact` mają `kind: quote`. Dla nich pola adresu to adres **dostawy** (nie łodzi), nazwa klienta w fabo powinna pochodzić z `company_name`, a lokalizacja (`latitude`, `longitude`, `location_source`) jest pusta. Dla `contact` nie ma łodzi, adresu, firmy ani zdjęć; treść wiadomości jest w `notes`, a wymagane jest imię i nazwisko oraz e-mail lub telefon.

### 3.2 Lista leadów

`GET /api/v1/leads/?status=new&limit=50&offset=0`

| Parametr | Domyślnie | Opis |
|---|---|---|
| `status` | `new` | `new` lub `rejected`; inny daje `400 {"detail": "Nieznany status."}` |
| `limit` | 50 | rozmiar strony |
| `offset` | 0 | przesunięcie |

Kolejność: od najstarszych (`created_at`). Odpowiedź `200`:

```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "public_id": "fa8ae9b7-d601-4a91-8a21-6158f4b9a3c8",
      "kind": "scan",
      "status": "new",
      "created_at": "2026-12-02T14:38:45.107268+01:00",
      "language": "pl",
      "first_name": "Anna",
      "last_name": "Nowak",
      "email": "anna@example.com",
      "phone": "600700800",
      "street": "Morska 5",
      "postal_code": "81-001",
      "city": "Gdynia",
      "country": "Polska",
      "latitude": "54.403100",
      "longitude": "18.670500",
      "location_source": "gps",
      "location_accuracy_m": 15,
      "boat_brand_name": "Bayliner",
      "boat_model_name": "742 Cuddy",
      "boat_model_external_id": "345",
      "deck_external_id": "901",
      "material": "vendeck",
      "product": "",
      "quantity": null,
      "notes": "Pilne",
      "consent_rodo": true,
      "consent_at": "2026-12-02T14:38:45.107113+01:00",
      "photos": [
        {
          "id": 17,
          "original_name": "IMG_0412.HEIC",
          "url": "https://api.vendeck.com/api/v1/leads/fa8ae9b7-…/photos/17/",
          "created_at": "2026-12-02T14:38:45.2+01:00"
        }
      ]
    }
  ]
}
```

Pola leada:

| Pole | Typ | Uwagi |
|---|---|---|
| `public_id` | UUID | klucz do ack/DELETE; zapisz w fabo (deduplikacja) |
| `kind` | `scan` \| `quote` \| `order` | `scan` — podano adres lub pinezkę (skanowanie na miejscu), `quote` — samo zapytanie o wycenę, `order` — zamówienie produktu (od 2026-12-17; wtedy `product` i `quantity` są ustawione, łódź zwykle pusta, adres to adres dostawy) |
| `status` | `new` \| `rejected` | |
| `created_at` | datetime | czas zgłoszenia |
| `language` | `pl` \| `en` \| `de` \| `cs` | język klienta — w nim kontaktować się / wysyłać e-maile (`de`, `cs` od 2026-12-10) |
| `first_name`, `last_name` | string ≤80 / ≤120 | formularz ma jedno pole „Imię i nazwisko”, dzielone po pierwszej spacji; `last_name` może być pusty |
| `email` | string | może być pusty — wymagany jest e-mail **lub** telefon |
| `phone` | string ≤32 | może być pusty — wymagany jest e-mail **lub** telefon |
| `street`, `postal_code`, `city`, `country` | string | adres łodzi (miejsca skanowania), a przy `topic: sheets`/`shipyard` adres dostawy (planowane); wszystkie puste, gdy klient go nie podał (zawsze przy `quote` bez pinezki) |
| `latitude`, `longitude` | string dziesiętny (6 miejsc) \| null | lokalizacja łodzi |
| `location_source` | `gps` \| `pin` \| `none` | `gps` — z telefonu, `pin` — pinezka na mapie, `none` — brak |
| `location_accuracy_m` | int \| null | dokładność GPS w metrach (tylko `gps`) |
| `boat_brand_name`, `boat_model_name` | string | marka/model łodzi (wpisane ręcznie lub skopiowane z katalogu) |
| `boat_model_external_id` | string \| null | ID modelu w fabo, gdy klient wybrał model z katalogu |
| `deck_external_id` | string \| null | ID pokładu w fabo, gdy klient zamawiał z karty pokładu |
| `material` | `vendeck` \| `evadek` \| `esthec` \| `sikafloor` \| `teak` \| `""` | preferowany materiał pokładu; `""` — klient prosi o doradzenie |
| `product` | string ≤40 | slug zamawianego produktu (tylko `kind: order`). Historyczne: `template-foil`, `primer-3m`, `solve`, `flat-fenders`; **planowane (T090):** dowolny slug (`^[a-z0-9]+(-[a-z0-9]+)*$`) ze `products.yaml` strony, np. `fish-ruler` |
| `product_name` | string ≤120 | **Wdrożone w kodzie fabostore (T091), niewdrożone na produkcji; czeka na fabo (REQ-W053).** Nazwa produktu po polsku z zamówienia (dla historycznych — nazwa z fabostore); do wyświetlania zamiast listy wyboru |
| `product_variant` | string ≤120 | **Wdrożone w kodzie fabostore (T091), niewdrożone na produkcji; czeka na fabo (REQ-W053).** Wybrany wariant (długość, wymiar); puste, gdy produkt nie ma wariantów |
| `quantity` | int \| null | ilość zamawianego produktu (`kind: order`) albo liczba arkuszy (`topic: sheets`, planowane) |
| `topic` | `general` \| `sheets` \| `shipyard` \| `contact` | **planowane.** Temat zgłoszenia; fabo, które go nie zna, ignoruje pole i czyta `notes` (podsumowanie) |
| `company_name` | string ≤120 | **planowane.** Firma (`sheets`, `shipyard`); w `general` puste |
| `sheet_color` | string ≤80 | **planowane.** Połączenie kolorów arkusza (np. `52/01`) albo `advise` (doradźcie); tylko `sheets` |
| `boat_models` | string ≤2000 | **planowane.** Modele i ilości w roku; tylko `shipyard` |
| `notes` | string | uwagi klienta |
| `consent_rodo`, `consent_at` | bool, datetime | zgoda i jej czas — zachować jako dowód zgody |
| `photos[]` | lista | `id`, `original_name`, `url` (do pobrania), `created_at`; może być pusta |

### 3.3 Szczegóły leada

`GET /api/v1/leads/{public_id}/` → `200` (ten sam obiekt co w liście) albo `404`, gdy lead nie istnieje lub jest jeszcze w obróbce.

### 3.4 Pobranie zdjęcia

`GET /api/v1/leads/{public_id}/photos/{photo_id}/` (dokładnie `url` z listy)

- `200`: plik `image/jpeg` (bez EXIF i GPS, dłuższy bok maks. 2560 px). Przy lokalnym storage plik oddaje Caddy (po nagłówku `X-Accel-Redirect`, klient go nie widzi).
- Przy storage S3 odpowiedzią jest **`302` na podpisany, czasowy URL**. Klient musi podążać za przekierowaniem i **nie wysyłać** nagłówka `Authorization` do hosta S3. `requests` usuwa go sam przy przekierowaniu na inny host; inne klienty trzeba sprawdzić.
- `404`: nieznany lead lub zdjęcie.

### 3.5 Potwierdzenie pobrania (ack) = usunięcie z fabostore

`POST /api/v1/leads/{public_id}/ack/`

```json
{"photo_ids": [17, 18]}
```

`photo_ids` to ID **wszystkich** zdjęć leada zapisanych w fabo. Pole jest wymagane; gdy lead nie ma zdjęć, wysyłasz `[]`. fabostore porównuje ten zestaw z własnym i usuwa lead tylko przy pełnej zgodności.

| Odpowiedź | Znaczenie | Co zrobić |
|---|---|---|
| `204` | lead i zdjęcia usunięte; także ponowny ack już usuniętego leada | oznaczyć w fabo jako potwierdzony |
| `409` | zestaw się nie zgadza, **nic nie usunięto**: `{"detail": "…", "missing_photo_ids": [18], "unexpected_photo_ids": []}` | dociągnąć brakujące zdjęcia (`missing_photo_ids`) albo poprawić listę i ponowić ack |
| `404` | nieznany `public_id` albo zdjęcia jeszcze w obróbce | zalogować |
| `400` | brak `photo_ids` / zły format | błąd klienta |

**Ack wysyłać dopiero po zatwierdzeniu transakcji w fabo i zapisaniu wszystkich plików.** Po `204` danych w fabostore już nie ma i nie da się ich pobrać ponownie.

### 3.6 Usunięcie leada na żądanie (RODO)

`DELETE /api/v1/leads/{public_id}/`

- `204`: usunięto. Także gdy lead był już usunięty (po ack, wcześniejszym DELETE albo po upływie retencji).
- `404`: `public_id` nigdy nie istniał.

Po ack dane są już tylko w fabo. Ten endpoint jest potrzebny tylko dla leada jeszcze niepobranego (np. klient prosi o usunięcie, zanim fabo go ściągnęło).

### 3.7 Zalecany task w fabo (Celery Beat, np. co 5 min)

```text
powtarzaj:
    page = GET /api/v1/leads/?status=new&limit=50          # zawsze offset=0
    jeśli page.results puste: koniec
    for lead in page.results:
        w transakcji: upsert leada w fabo po public_id      # task mógł paść w połowie
        dla każdego photo: jeśli photo.id nie zapisane → GET photo.url, zapisz plik
        po commicie: POST /leads/{public_id}/ack/ {"photo_ids": [ID zapisanych zdjęć]}
            204 → oznacz w fabo jako potwierdzony (lead znika z listy fabostore)
            409 → dociągnij missing_photo_ids i ponów ack raz; dalej 409 → zostaw na następny przebieg
    jeśli żaden lead z tej strony nie dostał 204: koniec   # same „wiszące” — nie zapętlaj się
```

Potwierdzone leady znikają z listy, więc kolejne strony pobiera się zawsze od `offset=0`.

---

## 4. Przykłady (curl)

```bash
export FS=https://api.vendeck.com/api/v1
export AUTH="Authorization: Api-Key <klucz>"

# Marka → model → pokład → grafika
curl -X PUT $FS/boat-brands/12/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"name": "Bayliner", "is_published": true}'
curl -X PUT $FS/boat-models/345/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"brand_external_id": "12", "name": "742 Cuddy", "year_from": 2014}'
curl -X PUT $FS/decks/901/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"boat_model_external_id": "345", "name_pl": "742 Cuddy kokpit", "updated_at": "2026-12-01T10:00:00+01:00", "variants": [{"external_id": "77", "deck_brand": "vendeck", "pattern": "P3"}]}'
curl -X PUT $FS/decks/901/images/5001/ -H "$AUTH" \
  -F file=@render.webp -F kind=pattern_render -F variant_external_id=77 -F position=0

# Ukrycie pokładu
curl -X DELETE $FS/decks/901/ -H "$AUTH"

# Leady
curl "$FS/leads/?status=new" -H "$AUTH"
curl -L -o 17.jpg "$FS/leads/<public_id>/photos/17/" -H "$AUTH"
curl -X POST $FS/leads/<public_id>/ack/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"photo_ids": [17]}'
curl -X DELETE $FS/leads/<public_id>/ -H "$AUTH"
```

## 5. Konfiguracja po stronie fabo

| Zmienna | Opis |
|---|---|
| `FABOSTORE_API_URL` | np. `https://api.vendeck.com/api/v1` |
| `FABOSTORE_API_KEY` | klucz z admina fabostore |
| `FABOSTORE_SYNC_ENABLED` | wyłącznik integracji (w DEV mock) |

Serwer fabo potrzebuje wychodzącego HTTPS do VPS fabostore. W fabostore nie trzeba otwierać żadnych portów w stronę LAN.
