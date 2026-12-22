# DO ZROBIENIA W FABO

Zmiany wymagane w repo `fabo`, żeby współpracowało z fabostore.

Oznaczenia: „→ przeniesione do fabo: REQ-xxx” — pozycja zaplanowana w fabo (`fabo/.support/requirements/REQ-xxx-*.md`); `[x]` + wersja fabo — wdrożone w fabo.
Kierunek komunikacji: zawsze fabo → fabostore (fabo stoi w LAN). Dokumentacja API: [API_FABO.md](API_FABO.md); schemat OpenAPI: `https://api.vendeck.com/api/docs/` (po zalogowaniu jako admin fabostore).

## Etap 1

### Dane katalogu
- [x] **Słownik marek i modeli łodzi z ID** (`BoatBrand`, `BoatModel`). Fabo jest źródłem prawdy. Dziś `ProductDeckProfile.boat_model` to zwykły tekst, więc potrzebne są migracja danych (tekst → FK) i porządki w duplikatach/literówkach. → **przeniesione do fabo: REQ-047** — **wykonane w fabo (REQ-047, przed wydaniem)**
- [x] **Pola EN** dla treści wysyłanych do fabostore: nazwa i opis pokładu, opis modelu łodzi (opcjonalne; jeśli puste, fabostore pokazuje PL). → **przeniesione do fabo: REQ-047** — **wykonane w fabo (REQ-047, przed wydaniem)**
- [x] **Flaga „publikuj w fabostore”** na pokładzie (oraz ewentualnie na marce/modelu), żeby fabo decydowało, co jest widoczne. → **przeniesione do fabo: REQ-047** — **wykonane w fabo (REQ-047, przed wydaniem)**
- [x] **Przekoszone grafiki wzorów** pokładu. Do potwierdzenia: czy fabo już je generuje, czy to nowa funkcja. → **przeniesione do fabo: REQ-047** — **wykonane w fabo (REQ-047, przed wydaniem)**
- [x] **Zdjęcia realizacji** przy pokładzie (opcjonalne). Do potwierdzenia: czy wystarczą `ProductAttachment`, czy potrzebny osobny model. → **przeniesione do fabo: REQ-047** — **wykonane w fabo (REQ-047, przed wydaniem)**
- [x] **Pełna konfiguracja pokładu wg zapisu marki** (`VENDECK · Teak (03) / Black (01) · P3 · S2`): nazwa i kod koloru wierzchniego i spodniego (dziś tylko HEX), kod wzoru, styl frezowania. fabostore pokaże „Kolor: Teak (03) / Black (01)”, „Wzór: P3”, „Styl: S2” (wymaga nowych pól w API — `Deck`). → **przeniesione do fabo: REQ-047** (pokład z wariantami kolor × wzór; `DeckVariant` i zmiana API po stronie fabostore — REQ-047 §2.6) — **wykonane w fabo (REQ-047, przed wydaniem)**
- [x] **Marka pokładu „other”**: ustalić, co fabo tam wysyła. Esthec, Sikafloor i teak to materiały w usłudze VENDECK, nie osobne marki — nie powinny trafiać do filtra „Marka pokładu”. → **przeniesione do fabo: REQ-047** (ustalenie: fabo nie wysyła pokładów z marką pustą/„other”; `other` znika z API) — **wykonane w fabo (REQ-047, przed wydaniem)**

### Integracja (klient fabostore)
- [ ] Klient API w `app/common/integrations/fabostore/` przez `guarded_request()` (mock w `ENVMODE=DEV`), nagłówek `Authorization: Api-Key …`. → **przeniesione do fabo: REQ-044** (część dla leadów); metody katalogu → **REQ-047** — **wykonane w fabo (REQ-047, przed wydaniem)**
- [ ] Ustawienia env: `FABOSTORE_API_URL`, `FABOSTORE_API_KEY`, `FABOSTORE_SYNC_ENABLED` + wpisy w `.env.*-sample`. → **przeniesione do fabo: REQ-044**
- [x] Wysyłka zmian: task Celery uruchamiany po zapisie (`transaction.on_commit`) marki, modelu, pokładu i grafik → `PUT`/`DELETE` w fabostore; ponawianie przy błędach. → **przeniesione do fabo: REQ-047** — **wykonane w fabo (REQ-047, przed wydaniem)**
- [x] Komenda `manage.py fabostore_full_sync` (pierwsza synchronizacja przez `POST /api/v1/catalog/bulk/`). → **przeniesione do fabo: REQ-047** — **wykonane w fabo (REQ-047, przed wydaniem)**
- [ ] Stan synchronizacji (ostatnia wysyłka, błędy) — np. w `apps/integrations` jak dla Fakturowni. → **przeniesione do fabo: REQ-044** (encja leadów); encja katalogu → **REQ-047** — **wykonane w fabo (REQ-047, przed wydaniem)**

### Leady skanowania
- [x] Model leada w fabo (dane klienta, adres, łódź, pokład, uwagi, język, zdjęcia, status obsługi). → **przeniesione do fabo: REQ-044** — **wykonane w fabo (REQ-044, v3.66.0)**
- [x] Task Celery Beat: pobieranie `GET /api/v1/leads/?status=new`, zapis leada i zdjęć, potem `POST …/ack/`. → **przeniesione do fabo: REQ-044** — **wykonane w fabo (REQ-044, v3.66.0)**
- [x] **Ack usuwa lead z fabostore** (rekord + zdjęcia, nieodwracalnie). Wysyłać go dopiero po commicie leada i zapisaniu wszystkich zdjęć w fabo, z treścią `{"photo_ids": [...]}` (ID wszystkich zapisanych zdjęć; `[]` gdy brak zdjęć). → **przeniesione do fabo: REQ-044** — **wykonane w fabo (REQ-044, v3.66.0)**
  - `204` — usunięty (także ponowne ack już usuniętego leada).
  - `409` — zestaw zdjęć się nie zgadza (`missing_photo_ids`, `unexpected_photo_ids`); nic nie usunięto → dociągnąć brakujące zdjęcia i ponowić ack.
  - `404` — nieznany `public_id` (albo zdjęcia leada jeszcze w obróbce).
- [x] Lead pojawia się w API dopiero po obróbce zdjęć (usunięcie EXIF/GPS) — zwykle chwilę po zgłoszeniu; wcześniej lista go nie zwraca, a szczegóły/zdjęcia/ack dają 404. → **przeniesione do fabo: REQ-044** — **wykonane w fabo (REQ-044, v3.66.0)**
- [x] Widok leadów w fabo (lista, szczegóły, zmiana statusu) + uprawnienia w `permission_groups.py`. → **przeniesione do fabo: REQ-044** — **wykonane w fabo (REQ-044, v3.66.0)**
- [x] Usuwanie leada na żądanie (RODO): usunięcie w fabo + `DELETE /api/v1/leads/{public_id}/` w fabostore. → **przeniesione do fabo: REQ-044** — **wykonane w fabo (REQ-044, v3.66.0)**
- [x] Zapis lokalizacji łodzi z leada: `latitude`, `longitude`, `location_source` (`gps` / `pin` / `none`), `location_accuracy_m`. → **przeniesione do fabo: REQ-044** — **wykonane w fabo (REQ-044, v3.66.0)**
- [ ] Leady bez współrzędnych (`location_source = none`): wyliczenie współrzędnych z adresu (geokodowanie, np. Nominatim) z oznaczeniem „przybliżone” i możliwością ręcznej poprawki.
- [ ] Planowanie trasy: propozycja kolejności odwiedzin wielu leadów w jednej podróży (np. OpenRouteService / GraphHopper / własny OSRM) — osobny plan w fabo.
- [ ] **Rodzaj leada i materiał** (nowe pola API, 2026-12-08): `kind` (`scan` / `quote`) i `material` (`vendeck` / `evadek` / `esthec` / `sikafloor` / `teak` / pusty). Zapisać w modelu leada w fabo, filtr po rodzaju w widoku leadów. Leady `quote` nie mają adresu ani współrzędnych — nie trafiają do planowania tras ani geokodowania. Opis: [API_FABO.md §3](API_FABO.md).
- [ ] **Język leada DE i CS** (nowe wartości API, 2026-12-10): `language` może być `de` albo `cs` (vendeck.com ma wersje `/de/` i `/cs/`). Dziś fabo zapisuje nieznany język jako `pl` (`LeadLanguage` ma tylko PL/EN) — klient z Niemiec dostałby kontakt po polsku. Dodać `DE`, `CS` do `LeadLanguage`; e-maile do klienta w tych językach albo, do czasu tłumaczeń, po angielsku.
- [ ] **Kontakt z leada — puste pola** (2026-12-08): `email` albo `phone` może być pusty (wymagane jedno z nich), `last_name` może być pusty (jedno pole „Imię i nazwisko” w formularzu). Model leada w fabo musi to przyjąć; e-maile do klienta tylko, gdy jest adres e-mail.
- [ ] **Zamówienie produktu** (nowy rodzaj leada, 2026-12-17): `kind: order` z polami `product` (`template-foil` / `primer-3m` / `solve` / `flat-fenders`) i `quantity`; adres w polach adresowych to **adres dostawy**, łódź zwykle pusta (folia: opcjonalny model w `boat_model_name`). Dodać `ORDER` do `LeadKind`, pola `product` i `quantity` do leada, widok listy i szczegółów. **Fabo musi być wdrożone przed fabostore z tą zmianą** — nieznany rodzaj fabo zapisuje jako `scan`, a ack usuwa lead z fabostore. → **przeniesione do fabo: REQ-W050**. Opis: [API_FABO.md §3](API_FABO.md).

### Temat zgłoszenia leada (arkusze, stocznia) — plan 2026-12-17 → **przeniesione do fabo: REQ-W051** (zmergowane w fabo: PR #54; release v3.75.0: PR #55, czeka na merge i wdrożenie)
- [ ] **Odczyt nowych pól leada** z `GET /api/v1/leads/`: `topic` (`general` \| `sheets` \| `shipyard` \| `contact`), `company_name`, `sheet_color` (np. `52/01` albo `advise`), `boat_models`; `quantity` także przy `topic: sheets` (liczba arkuszy). Zapis w modelu leada i pokazanie w liście i widoku (rodzaj „Wycena: arkusze”, „Wycena: stocznia”, filtr po temacie). Do czasu wdrożenia fabo czyta podsumowanie z `notes` (zaczyna się od `[Arkusze]` albo `[Stocznia]`) — nic nie ginie po `ack`. (T086)
- [ ] **Konwersja leada na klienta** (`convert_lead_to_customer`): dla `sheets` i `shipyard` nazwą klienta jest `company_name` (nie imię i nazwisko), a adres to **dostawa**, nie „Miejsce łodzi”; lokalizacja pusta. (T086)
- [ ] **Temat `contact` (formularz kontaktowy):** zwykła wiadomość, `kind: quote`, treść w `notes` (bez doklejonego podsumowania), bez firmy, adresu, łodzi i zdjęć. W liście i widoku leada: rodzaj „Kontakt (wiadomość)”, filtr po temacie, treść wiadomości widoczna w uwagach; klient w fabo z imienia i nazwiska. (T096)
- [ ] **Kolejność wdrożenia:** release fabo → deploy fabostore (migracja `leads.0004`) → strona. Odwrotnie lead zostanie zinterpretowany jak zwykła wycena, a `ack` skasuje go z fabostore.

### Infrastruktura
- [ ] Serwer fabo musi mieć wychodzący dostęp HTTPS do VPS fabostore (`api.vendeck.com`, port 443).
- [ ] Konfiguracja integracji: `FABOSTORE_API_URL=https://api.vendeck.com/api/v1` (+ `FABOSTORE_API_KEY` z admina fabostore). Krok po kroku: [WDROZENIE_FABO.md](WDROZENIE_FABO.md).

### Zmiana domeny API: products.vendeck.com → api.vendeck.com (decyzja 2026-12-09)
fabostore staje się samym backendem (API + admin), bez stron publicznych. Katalog i formularze leadów wyświetla vendeck.com przez publiczne API. Ścieżki `/api/v1/…`, klucz API i kontrakt bez zmian — zmienia się tylko host. `products.vendeck.com` nie działał produkcyjnie, więc nie ma okresu przejściowego. Instrukcja wdrożenia: [WDROZENIE_FABO.md](WDROZENIE_FABO.md).
- [ ] `FABOSTORE_API_URL=https://api.vendeck.com/api/v1` w `.env.*` i `.env.*-sample` fabo (przełączyć w dniu przełączenia fabostore; termin podamy).
- [ ] Wychodzący dostęp HTTPS z serwera fabo do `api.vendeck.com:443` (zapora/proxy, jeśli filtruje po nazwie hosta).
- [ ] Linki do fabostore w fabo (np. „zobacz w katalogu”, URL-e zdjęć leadów zapisane w bazie, dokumentacja): przestawić na nowy host; publiczne strony katalogu będą na vendeck.com, nie w fabostore.
- [ ] Po przełączeniu: sprawdzić synchronizację katalogu (`PUT` pokładu) i pobieranie leadów (`GET` + `ack`) na nowym hoście.

## Kontrakt API fabostore

Pełna dokumentacja endpointów, pól, kodów odpowiedzi i zalecanych przepływów: [API_FABO.md](API_FABO.md).

## Etap 2 — odłożony
Konta monterów usunięte z fabostore (2026-12-09). Zlecenia montażu i zamówienia monterów — do ponownego zaplanowania od zera; na razie nic do zrobienia w fabo.

## Polityka prywatności — retencja leadów
- [x] Leady pobrane z fabostore (dane kontaktowe, adres, współrzędne, zdjęcia) przechowywać zgodnie z polityką: do żądania usunięcia, maks. 3 lata od ostatniego kontaktu (chyba że lead przeszedł w zamówienie/umowę). → **przeniesione do fabo: REQ-044** — **wykonane w fabo (REQ-044, v3.66.0)**
- [x] Zapisywać datę ostatniego kontaktu z klientem (podstawa do liczenia terminu). → **przeniesione do fabo: REQ-044** — **wykonane w fabo (REQ-044, v3.66.0)**
- [x] Usunięcie na żądanie: po ack dane są już tylko w fabo — usunąć je w fabo. `DELETE /api/v1/leads/{public_id}/` w fabostore potrzebny tylko dla leada jeszcze niepobranego. → **przeniesione do fabo: REQ-044** — **wykonane w fabo (REQ-044, v3.66.0)**

## Zamówienia produktów „ogólne” (T090–T092, 2026-12-17)

Fabostore (T091) przyjmuje dowolny slug produktu ze strony (`product`, ≤40 znaków) razem z `product_name` (nazwa PL) i `product_variant`. Zamówienia czterech produktów historycznych wyglądają jak dotąd.

- [ ] **`Lead.product` bez listy wyboru** (max_length 16 → 40), pola `product_name` i `product_variant`. API fabo zwraca `product_name` zawsze (dla historycznych — nazwa z fabostore), więc fabo pokazuje nazwę wprost z payloadu zamiast `get_product_display()`; lista leadów, modal i konwersja pokazują „nazwa — wariant”. → REQ-W053 (T092)
- Kolejność wdrożenia: najpierw fabo (migracja), potem fabostore (migracja `leads.0005`), na końcu strona. Do czasu wdrożenia fabo serwer dopisuje do `notes` linię `[Produkt] nazwa — wariant` (dla slugów spoza listy historycznej).

## Podmiana koloru pokładu na vendeck.com (plan 2026-12-22)

Plan całości: `vendeck/06_strona-www/2026-12-22_strona_plan-podmiana-kolorow.md`. API: [API_FABO.md §2.7](API_FABO.md).

- [ ] **Mapa kolorów** (`kind=color_map`) na każdą parę pokład × wzór z wariantów: render z wierzchem `#FF0000` i fugą `#00FF00`, WebP **lossless**, pole `pattern` = kod wzoru jak w wariancie. DELETE, gdy znika ostatni wariant z tym wzorem.
- [ ] **ID mapy** unikalne w pokładzie razem z grafikami wzoru i zdjęciami (wspólna przestrzeń `image_external_id`).
- [ ] **Kolory pianki z repo marki** (`vendeck/03_produkty/linie-produktowe/kolory-vendeck.json`): nadpisać hex materiałów na produkcji (Winter grey, Light grey, Lime green), wycofać Light blue (11).
- [ ] **Kolejność wdrożenia:** najpierw fabostore z obsługą `color_map`, potem fabo (stare fabostore odpowie `400`).
