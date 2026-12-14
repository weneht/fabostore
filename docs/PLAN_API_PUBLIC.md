# Plan: fabostore jako backend (API) dla vendeck.com

> **Zmiana (2026-12-14):** katalog (`catalog/`) przeniesiony z publicznego API do osobnego API buildu `/api/build/v1/` z kluczem `BuildAPIKey` ([API_BUILD.md](API_BUILD.md)); wyszukiwarka na żywo (`search/`) i `brands/…` usunięte — wyszukiwarka działa na statycznym indeksie generowanym w buildzie strony. Publiczne zostają tylko leady ([API_PUBLIC.md](API_PUBLIC.md)). Opisy etapów 1 i diagram poniżej to stan z 2026-12-09.
>
> **Status (2026-12-09):** etapy 1–2 zrealizowane (publiczne API katalogu i leadów: [API_PUBLIC.md](API_PUBLIC.md)); etap 3 zrealizowany poza polityką prywatności i przeglądem tekstów; etap 5 (sprzątanie fabostore) zrobiony w kodzie fabostore — zostaje część w html-vendeck i repo marki; etap 4 (wdrożenie) przygotowany, do wykonania na serwerze już z wersją po sprzątaniu.

## Cel

fabostore przestaje wyświetlać strony. Zostaje backendem: publiczne API dla vendeck.com (katalog, wyszukiwarka, leady), API dla fabo (bez zmian) i panel admina. Katalog, wyszukiwarkę i formularze skanowania/wyceny wyświetla vendeck.com (statyczny HTML na kei.pl, Alpine).

```
przeglądarka (vendeck.com)  ──fetch JSON──►  api.vendeck.com/api/public/v1/   (bez klucza, CORS, throttling)
build strony (npm run build) ──GET───────►   api.vendeck.com/api/public/v1/   (statyczne strony modeli łodzi)
fabo (LAN)                   ──Api-Key───►   api.vendeck.com/api/v1/          (bez zmian)
admin                        ────────────►   api.vendeck.com/admin/
```

## Decyzje (2026-12-09)

| # | Temat | Decyzja |
|---|---|---|
| 1 | Strony katalogu | Strony marek i modeli łodzi generowane statycznie w buildzie strony (SEO); wyszukiwarka na żywo z API w przeglądarce. Zmiana w katalogu wymaga przebudowy i wdrożenia strony. |
| 2 | Konta monterów | Logowanie, `/konto/` i reset hasła znikają. Etap 2 (zlecenia monterów) — do ponownego zaplanowania. |
| 3 | Domena | `products.vendeck.com` → `api.vendeck.com`. Zmiany w fabo: [DO_ZROBIENIA_W_FABO.md](DO_ZROBIENIA_W_FABO.md). |
| 4 | Antyspam | Bez captchy: honeypot + minimalny czas wypełnienia + limity (IP i globalny) + walidacja plików. |
| 5 | Service worker strony | Odpowiedzi API nie są cache'owane (SW pomija inne domeny — bez zmian). Formularz offline: komunikat, dane zostają w polach, bez Background Sync. |
| 6 | Grafiki pokładów | Build strony pobiera grafiki z API i przetwarza je własnym potokiem obrazów (AVIF/WebP, hash w nazwie). Z API (`/media/`) korzysta tylko wyszukiwarka (miniatury). |

## Etapy

### 1. Publiczne API katalogu (fabostore) — zrobione 2026-12-09

`/api/public/v1/`, tylko `GET`, bez klucza, język `?lang=pl|en` (brak EN → PL).

- `search/?q=` — modele łodzi: marka, model, slugi, liczba pokładów, miniatura. Logika obecnego `SearchView` przeniesiona do `catalog/services.py` (min. 2 znaki, limit 30).
- `brands/` — marki z liczbą modeli.
- `brands/{slug}/` — marka z modelami.
- `brands/{slug}/models/{slug}/` — model: pokłady, warianty (marka pokładu, kolory z kodem, wzór, styl), grafiki (pełne URL-e, `kind`), materiały alternatywne (`ALTERNATIVE_MATERIALS`).
- `catalog/` — pełny katalog jednym żądaniem dla buildu strony (marki → modele → pokłady → warianty → grafiki). Zmianę katalogu build wykrywa po `ETag` (bez pola `updated_at` — usunięcia wariantów nie zostawiają daty).
- Tylko obiekty widoczne wg reguł z [API_FABO.md §2.3](API_FABO.md). Bez `external_id`, dat z fabo i flag publikacji.
- `django-cors-headers`: dozwolone `https://vendeck.com`, `https://www.vendeck.com` + `http://localhost:8080` w DEV (env `CORS_ALLOWED_ORIGINS`).
- `Cache-Control: public, max-age=300` + ETag dla katalogu; osobny throttling anonimów (`ScopedRateThrottle`, env).
- Osobna klasa bazowa (np. `PublicAPIView`, `@login_not_required`, bez API key), żeby nie pomylić z `FaboAPIView`.
- Testy: widoczność, fallback EN→PL, CORS, throttling, brak pól wewnętrznych.

### 2. Publiczne API leadów (fabostore) — zrobione 2026-12-09

Odstępstwa: `boat_model` i `deck` jako `id` z publicznego katalogu (pole `id` dodane do modeli i pokładów); token formularza zwraca `leads/config/`; format zdjęć sprawdzany po zawartości także w formularzu HTML.


- `GET leads/config/?lang=&mode=scan|quote` — limity zdjęć i rozmiaru, materiały, kraje, konfiguracja mapy (`MAP_TILE_URL`, atrybucja), domyślny kraj.
- `POST leads/` (multipart) — pola jak `ScanLeadForm`: dane kontaktowe, adres (scan), łódź (`boat_model` slug lub tekst), `deck` (opcj.), `material`, uwagi, zdjęcia, lokalizacja, `mode`, `lang`, zgoda RODO, honeypot `website`, znacznik czasu formularza.
  - `201 {"ok": true, "has_email": …}`; `400 {"pole": ["komunikat"]}` w języku `lang`; `429` przy limicie.
  - Walidacja i zapis przez istniejące `ScanLeadForm` / `create_lead` / `register_submission` — bez duplikowania logiki.
- Bez sesji i CSRF (`csrf_exempt` tylko na tym endpoincie). Zabezpieczenia:
  - honeypot (już jest) — przy trafieniu udajemy sukces (`201`), lead nie powstaje,
  - minimalny czas wypełnienia (~3 s): znacznik czasu podpisany `django.core.signing` przez `leads/config/`, sprawdzany w `POST` (też maks. wiek, np. 24 h),
  - limit z IP (`is_rate_limited`) + globalny limit na godzinę (env) z e-mailem do zespołu przy przekroczeniu,
  - nginx `client_max_body_size`, limit liczby i rozmiaru plików, typ sprawdzany po zawartości (Pillow), usuwanie EXIF/GPS (jest),
  - CORS i `Origin` tylko jako dodatkowy filtr przeglądarek, nie zabezpieczenie.
- E-mail potwierdzający zostaje w fabostore; linki w mailach → vendeck.com.
- [API_FABO.md](API_FABO.md) bez zmian w kontrakcie (leady z formularza strony mają te same pola).

### 3. vendeck.com (`~/dev/html/html-vendeck`) — zrobione 2026-12-09 (bez polityki prywatności)

Realizacja: `scripts/catalog.mjs` (pobranie katalogu i grafik), `scripts/lib/catalog.mjs` (strony `/katalog/…`, `/en/catalogue/…`, wyszukiwarka), `scripts/lib/leadform.mjs` (formularz), komponenty Alpine w `src/js/app.js`; strony `/skanowanie/`, `/wycena/`, `/en/quote/`. Brak API w buildzie → ostatni snapshot z `.cache/`, przy `npm run deploy` błąd (`CATALOG_REQUIRED=1`). Podziękowanie po wysłaniu — w miejscu formularza (bez osobnej strony). CSP na stronie nie ma — nic do zmiany w `.htaccess`. Opis: `README.md` strony → „Katalog łodzi i formularze”.

Zostaje: polityka prywatności na vendeck.com (sekcja o formularzach i lokalizacji, kotwica `#lokalizacja`) i link do niej w formularzach; przegląd tekstów UI (`/brand-review`).

Plan:

- Build: pobranie `catalog/` z API (env `VENDECK_API_URL`), generowanie stron `/katalog/<marka>/` i `/katalog/<marka>/<model>/` (PL/EN, hreflang, sitemap, JSON-LD), grafiki pokładów do potoku obrazów. Brak API w buildzie → błąd albo ostatni zapisany snapshot (do ustalenia przy realizacji).
- Wyszukiwarka (Alpine + `fetch`, opóźnienie 300 ms) na stronie głównej i `/wlasciciele-lodzi/`; wyniki linkują do statycznych stron modeli.
- Formularz skanowania i wyceny (strona w PL/EN): podgląd zdjęć, mapa Leaflet (vendor z npm), obsługa błędów pól z API, strona „dziękujemy”, komunikat offline.
- Polityka prywatności tylko na vendeck.com (z sekcją o lokalizacji); odbiorca danych: serwer API.
- `.htaccess`: jeśli jest CSP — `connect-src` i `img-src` dla `api.vendeck.com`.
- Usunięcie `external` z `site.yaml`, `{{ ext }}` z treści, linków products.vendeck.com z nagłówka (`layout.mjs`).
- Teksty UI: `/copywriting`, `/brand-review`; grafiki pokładów zgodne z `/deck-drawing-protection` (raster z deformacją z fabo — bez zmian).

### 4. Przełączenie — przygotowane 2026-12-09, do wykonania na VPS (po etapie 5)

Instrukcje: [WDROZENIE_API.md](WDROZENIE_API.md) (VPS, DNS w kei.pl, certyfikat, `.env.prod`, weryfikacja, deploy strony), [WDROZENIE_FABO.md](WDROZENIE_FABO.md) (fabo).

Ustalenia przy przygotowaniu:
- `products.vendeck.com` nigdy nie działał produkcyjnie (wildcard DNS `*.vendeck.com` → hosting kei.pl), więc **bez 301 i okresu przejściowego** — fabo od razu na `api.vendeck.com`.
- `.env.prod-sample`, dokumentacja i przykłady API na `api.vendeck.com`.
- nginx: do aplikacji tylko `/api/`, `/admin/`, zdjęcia leadów w adminie, `/healthz/`; reszta → 301 na `https://vendeck.com/`, `robots.txt` blokuje indeksowanie. Stare strony fabostore są więc niedostępne już przed etapem 5.

Kolejność: repo na GitHub → VPS → DNS `api` → `.env.prod` → certyfikat → `deploy.sh` → weryfikacja → klucz API i pełna synchronizacja z fabo → deploy vendeck.com → test leada przez fabo.

### 5. Sprzątanie fabostore — zrobione 2026-12-09 (poza html-vendeck i repo marki)

Decyzje (2026-12-09): sprzątanie **przed** pierwszym wdrożeniem — na VPS trafia od razu wersja finalna. Konta monterów i grupa `INSTALLER` usunięte bez migracji danych (powrót do tematu = nowy moduł od zera). Leady zostają jako backend (modele, `ScanLeadForm`, serwisy, maile, Celery); widoki i szablony formularza usunięte. Migracje wygenerowane od nowa (`0001_initial` w każdej aplikacji) — produkcja nie miała jeszcze bazy, baza DEV odtworzona.

Realizacja:
- Usunięte: aplikacja `pages` (strona główna, polityka prywatności, PWA, `robots.txt`, przełącznik języka), widoki i URL-e `catalog`, `leads`, `users`, `i18n_patterns`, `LocaleMiddleware`, szablony stron, Tailwind/npm (`package.json`), vendor JS, fonty i ikony, `vendeck_brand.py`, `django-htmx`, `django-widget-tweaks`, context processory, ustawienia `PRIVACY_*` (poza `PRIVACY_LEAD_RETENTION_YEARS`).
- `users`: `CustomUser` bez pól monterów (`phone`, `language`, `is_locked`, `locked_at`, `must_change_password`) i bez uprawnienia `access_installer_area`; usunięte `LoginAttempt` (z taskiem czyszczącym), `permission_groups.py`, `setup_groups`, logowanie, `/konto/`, reset hasła i maile o haśle. Logowanie tylko do admina (`LOGIN_URL = admin:login`).
- Podgląd zdjęcia leada w adminie pod `/admin/leads/scanlead/photos/<id>/` (wymaga prawa podglądu leadów); nginx przepuszcza już tylko `/api/`, `/admin/`, `/healthz/`.
- Strony błędów: JSON `{"detail": …}` pod `/api/`, minimalny HTML dla reszty (`theme/templates/error.html`).
- `get_client_ip` / `get_user_agent` → `common/request.py`.
- Testy formularza leada przepisane na publiczne API; nowe testy: brak stron publicznych (404), 404 JSON w API, podgląd zdjęć w adminie, logowanie do admina.
- `deploy.sh` bez `npm` i `setup_groups`; `WDROZENIE_API.md` bez Node.js na VPS; `STYLE.md` → `docs/archiwum/`.

Zostaje:
- html-vendeck: usunąć `export:fabostore` i `scripts/export-fabostore.mjs`, blok `<fabostore>` w `app.js`.
- Repo marki: `CLAUDE.md` (sekcja fabostore), `06_strona-www/README.md`, `TODO.md`, `log-decyzji.md`.

Plan pierwotny:


- Usunąć: widoki i URL-e stron (`pages`, `catalog`, `leads`, `users` — poza adminem), `i18n_patterns`, `theme/templates` (poza adminem, mailami i stronami błędów API), Tailwind/npm/vendor JS, PWA (manifest, `sw.js`, offline), `vendeck_brand.py` i pliki z eksportu strony, `LoginAttempt` dla logowania montera (zostaje dla admina, jeśli używany).
- Usunąć grupę `INSTALLER` i e-maile do monterów (migracja danych: konta monterów — do decyzji przy realizacji).
- html-vendeck: usunąć `export:fabostore` i `scripts/export-fabostore.mjs`, blok `<fabostore>` w `app.js`.
- Dokumentacja: `README.md`, `CLAUDE.md`, `PLAN.md` (odnośnik do tego planu), `STYLE.md` (do archiwum), nowy `docs/API_PUBLIC.md`; w repo marki `CLAUDE.md` (sekcja fabostore), `06_strona-www/README.md`, `TODO.md`, `log-decyzji.md`.

## Weryfikacja

- `uv run pytest`: publiczne API (widoczność, język, CORS, throttling), lead (sukces, błędy pól, honeypot, za szybkie wysłanie, limit IP i globalny, zły typ pliku, za duży plik), brak dostępu do zdjęć leadów bez klucza.
- Lokalnie: strona (`npm run dev`, :8080) + fabostore (:8200) — wyszukiwarka, strona modelu z buildu, lead ze zdjęciem HEIC i lokalizacją z telefonu w LAN, wersja EN.
- Po wdrożeniu: 301 ze starych adresów, fabo pobiera lead i robi ack na `api.vendeck.com`.
