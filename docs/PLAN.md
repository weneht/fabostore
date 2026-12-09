# Plan: fabostore — publiczny katalog pokładów + API dla fabo

> **Status (2026-12-02):** etap 1 (pkt 0–4) zrealizowany. Odstępstwa od planu — sekcja „Realizacja: odstępstwa” na końcu.
>
> **Archiwum (2026-12-09):** plan nieaktualny — fabostore jest samym backendem (API + admin) dla vendeck.com; strony, PWA i konta monterów usunięte. Aktualny plan: [PLAN_API_PUBLIC.md](PLAN_API_PUBLIC.md).

## Context

Fabo (aplikacja wewnętrzna, LAN `fabo.lan`) zarządza produktami, w tym pokładami (`Product` typu `poklad` + `ProductDeckProfile.boat_model`). Potrzebny jest publiczny, mobile‑first serwis **fabostore** (PL + EN):
- katalog pokładów pogrupowany po marce i modelu łodzi, z wyszukiwarką (dla wszystkich, **bez cen**),
- formularz leada „skanowanie łodzi” (dane, adres, zdjęcia, uwagi),
- konta monterów (zakłada admin); zlecenia montażu ze zdjęciami i zamówienia — **etap 2**,
- PWA (strona instalowalna na telefonie).

Kluczowe ograniczenie: **fabo stoi w LAN**, więc fabostore nigdy nie łączy się do fabo. Kierunek komunikacji zawsze fabo → fabostore: fabo **wypycha** produkty i **pobiera** leady przez REST API fabostore.

Repo `fabostore` jest puste (git + origin `github.com/weneht/fabostore`).

## Stack i decyzje

| Obszar | Wybór | Uwagi / różnica względem fabo |
|---|---|---|
| Python / pakiety | Python 3.12+, **uv** (`pyproject.toml`, `uv.lock`) | Django 6 wymaga ≥3.12 (fabo: 3.11) |
| Django | 6.0.* | `LoginRequiredMiddleware` jak w fabo + `@login_not_required` dla widoków publicznych |
| Baza | PostgreSQL (aktualna stabilna), **psycopg 3** | fabo: psycopg2; FTS + `pg_trgm` do wyszukiwarki |
| API | DRF + drf-spectacular + djangorestframework-api-key | nowość względem fabo; wzorzec z `fabo/.agent/rules/django-style.md`, `security.md` |
| Async | Celery + Redis (+ django-celery-beat) | konfiguracja 1:1 z `fabo/app/config/celery.py` |
| Frontend | **najnowsze** Tailwind (4.x, `@tailwindcss/cli`, konfiguracja w CSS), htmx (2.x, django-htmx), Alpine.js, Choices.js — vendorowane do static przez npm | mechanizm jak `fabo/package.json` (`vendor:js`, `build`); wersje sprawdzane i przypinane przy bootstrapie |
| i18n | PL (domyślny) + EN: `i18n_patterns` (`/pl/`, `/en/`), `.po` dla UI, **django-modeltranslation** dla treści (nazwy, opisy) | fabo ma pl/en tylko dla UI |
| PWA | manifest + service worker (cache statyk, strona offline) | `<input type="file" accept="image/*" capture>` |
| Obrazy | Pillow + **pillow-heif** (zdjęcia z iPhone), resize + usuwanie EXIF/GPS w Celery | |
| Storage mediów | `STORAGES` przełączalne env: lokalnie na VPS (domyślnie) / S3 (django-storages, np. OVH Object Storage) | |
| Env | `os.environ` + helpery `_env_*` jak w fabo, `.env.dev-sample`, `.env.prod-sample` | |
| Testy / lint | pytest, pytest-django, factory-boy, ruff (lint+format) | |
| Hosting | VPS OVH, Docker Compose + nginx + HTTPS (Let's Encrypt), własna domena — do ustalenia | fabo: LAN, HTTP |

## Struktura projektu (wzór fabo)

```
fabostore/
├── app/
│   ├── config/            # settings.py (ENVMODE=DEV|PROD), settings_test.py, celery.py, urls.py, views.py
│   ├── apps/
│   │   ├── users/         # CustomUser (login e-mail), permission_groups.py, setup_groups
│   │   ├── catalog/       # marki/modele łodzi, pokłady, grafiki, wyszukiwarka
│   │   ├── leads/         # leady skanowania + zdjęcia
│   │   ├── api/           # DRF: routery v1, uwierzytelnianie API key, schema
│   │   ├── pages/         # strona główna, polityka prywatności/RODO, PWA (manifest, sw.js)
│   │   └── (etap 2: installations/, orders/)
│   ├── common/            # z fabo: models/abstract.py, htmx.py, middleware.py, media.py, log_redaction
│   ├── theme/             # templates/, static/, static_src/ (Tailwind), locale/
│   ├── conftest.py, pytest.ini, manage.py
│   ├── Dockerfile, Dockerfile.prod, entrypoint.prod.sh, entrypoint.celery.sh
├── nginx/
├── docker-compose.yml, docker-compose.prod.yml, deploy.sh
├── pyproject.toml, uv.lock, package.json
├── .env.dev-sample, .env.prod-sample
├── CLAUDE.md, README.md, docs/
```

Do skopiowania/zaadaptowania z fabo: `app/config/` (settings, celery, views błędów), `app/common/models/abstract.py`, `app/common/htmx.py`, `app/common/middleware.py`, `log_redaction`, `apps/users` (CustomUser, `LoginAttempt`, `permission_groups.py`, `setup_groups`), `app/theme/templates/base.html`, `_partials/`, `_components/`, `package.json` scripts, oba docker-compose, `Dockerfile.prod`, entrypointy, `deploy.sh`, `nginx/`, `.agent/rules`. Bez modułów domenowych fabo (Fakturownia, DPD, PDF itd.). Tailwind 3 → 4: szablony z fabo wymagają przejrzenia klas (zmiany nazw w v4).

## Modele

**catalog** (grupowanie: marka łodzi → model łodzi → pokłady)
- `BoatBrand`: `external_id`, `name`, `slug`, `logo` (opcj.), `is_published`.
- `BoatModel`: `external_id`, `brand` (FK), `name`, `slug`, `year_from`/`year_to` (opcj.), `description` (PL/EN), `is_published`, `search_vector` (GIN) + trigram na `brand.name`/`name`.
- `Deck` (pokład = produkt z fabo): `external_id` (unikalny, ID z fabo), `boat_model` (FK), `name` (PL/EN), `description` (PL/EN), `position`, `is_published`, `fabo_updated_at`. Bez cen.
- `DeckVariant` (wariant pokładu, fabo REQ-047): `deck`, `external_id`, `deck_brand` (vendeck/evadek), kod/nazwa/HEX koloru wierzchniego i spodniego, `pattern` (np. P3), `style` (np. S2), `position`, `is_published`. Pokład widoczny tylko z opublikowanym wariantem.
- `DeckImage`: `deck`, `variant` (dla pattern_render), `external_id`, `image`, `kind` (**pattern_render** — wygenerowana przekoszona grafika wzoru wariantu / **realization** — zdjęcie realizacji pokładu, opcjonalne), `position`.
- **Źródło prawdy dla marek i modeli łodzi: fabo.** `BoatBrand`/`BoatModel` mają `external_id` z fabo i są zasilane wyłącznie przez API; w adminie fabostore tylko do odczytu (poza `is_published`). Zależność: fabo musi wystawiać marki/modele jako słownik z ID (dziś `boat_model` to tekst w `ProductDeckProfile`) — zmiana po stronie fabo.
- **Tłumaczenia**: pola PL/EN wysyła fabo; brak EN → wyświetlany PL (fallback w modeltranslation).

**leads**
- `ScanLead`: `public_id` (UUID), imię/nazwisko, e‑mail, telefon, adres (ulica, kod, miasto, kraj), `boat_brand`/`boat_model` (tekst + FK opcj. do `BoatModel`), `deck` (FK opcj. — „chcę taki pokład”), `notes`, `language` (pl/en), `consent_rodo` + `consent_at`, `status` (new / rejected), `source_ip`, `user_agent`.
- `ScanLeadPhoto`: `lead`, `image`, `original_name`.
- **Ack z fabo usuwa lead** (patrz „Dodane po etapie 1”). **Usuwanie na żądanie**: serwis `delete_lead(lead_id)` (rekord + pliki), akcja w adminie; endpoint API, żeby fabo też mógł zlecić usunięcie.

**users**: `CustomUser` (e‑mail jako login, `must_change_password`, `language`). Grupa `INSTALLER` w `permission_groups.py`. Konto tworzy admin w Django Admin; monter dostaje link do ustawienia hasła i musi zmienić hasło przy pierwszym logowaniu.

## API (`/api/v1/`, DRF, auth: `Authorization: Api-Key …`, jeden klucz dla fabo, throttling)

Katalog (fabo → fabostore, push, idempotentnie):
- `PUT /api/v1/boat-brands/{external_id}/`, `PUT /api/v1/boat-models/{external_id}/` — upsert marek i modeli (PL/EN), `DELETE` = ukrycie.
- `PUT /api/v1/decks/{external_id}/` — upsert pokładu (JSON, `boat_model_external_id`, pola PL/EN; EN opcjonalne).
- `DELETE /api/v1/decks/{external_id}/` — ukrycie (`is_published=False`).
- `PUT /api/v1/decks/{external_id}/images/{image_external_id}/` — upload grafiki/zdjęcia (multipart, `kind`), `DELETE` analogicznie.
- `POST /api/v1/catalog/bulk/` — wsadowy upsert marek, modeli i pokładów (początkowa synchronizacja).

Leady (fabo pobiera, pull):
- `GET /api/v1/leads/?status=new` — lista z URL‑ami do zdjęć.
- `GET /api/v1/leads/{public_id}/photos/{id}/` — pobranie pliku (tylko z API key).
- `POST /api/v1/leads/{public_id}/ack/` — potwierdzenie pobrania = usunięcie leada i zdjęć z fabostore.
- `DELETE /api/v1/leads/{public_id}/` — usunięcie na żądanie (RODO).

Schema OpenAPI: `/api/schema/` + Swagger UI tylko dla admina.

Zmiany po stronie fabo (osobne zadanie w repo fabo): klient fabostore przez `guarded_request()`, generowanie przekoszonych grafik wzorów, task wysyłający pokład po zmianie, task Celery Beat pobierający leady.

## Styl wizualny

- Jasny, minimalistyczny, **na wzór vendeck.com**: dużo bieli i przestrzeni, oszczędna typografia, duże zdjęcia/grafiki produktów jako główny element, stonowane akcenty kolorystyczne.
- Przed etapem 0: przegląd vendeck.com (paleta, fonty, siatka, karty produktów, nawigacja) i spisanie design tokens w Tailwind 4 (`@theme`: kolory, fonty, promienie, cienie) + krótki `docs/STYLE.md`.
- Wzorujemy się na stylu, nie kopiujemy logo, grafik ani tekstów vendeck.
- Komponenty (`_components/`) z fabo przenosimy tylko jako strukturę/logikę; wygląd od nowa w tym stylu.

## Widoki i UX (mobile first, PL/EN)

- **Publiczne**: start `/` z wyszukiwarką (htmx `hx-get`, `hx-trigger="input changed delay:300ms"`, partial wyników) po marce/modelu łodzi; lista marek → modele → **strona modelu łodzi** z dostępnymi pokładami (grafiki wzorów, kolory, zdjęcia realizacji) i CTA „Zamów skanowanie”. Filtry (marka pokładu) przez Choices.js. Przełącznik języka.
- **Lead**: `/skanowanie/` (opcjonalnie z `?deck=` / `?model=`), formularz z wieloma zdjęciami (podgląd w Alpine), zgoda RODO, honeypot + limit zgłoszeń z IP (cache Redis), e‑mail potwierdzający w języku klienta (Celery); strona „dziękujemy”.
- **Monter** (etap 1): logowanie + strona użytkownika `/konto/` (dane konta, zmiana hasła, wylogowanie). Katalog taki sam jak publiczny. Panel zleceń/zdjęć — etap 2.
- Layout: dolna nawigacja na mobile, duże pola dotykowe, `base.html` z `hx-headers` CSRF jak w fabo.
- PWA: `manifest.webmanifest`, `sw.js` z roota (scope `/`), ikony, strona offline.

## Bezpieczeństwo i RODO

- API key hashowany, tylko HTTPS, throttling.
- Zdjęcia leadów prywatne — serwowane tylko przez API/adminowi (`X-Accel-Redirect` jak w fabo; przy S3 — podpisane URL). Grafiki katalogu publiczne.
- Usuwanie EXIF/GPS, limit rozmiaru i liczby plików, walidacja typu.
- Dane przechowywane bezterminowo, usuwanie na żądanie (admin + API); polityka prywatności PL/EN.
- Limit prób logowania (`LoginAttempt` z fabo).

## Etapy

**Etap 1**
0. **Bootstrap**: uv + Django 6, struktura, settings z env, i18n PL/EN, docker-compose (app, db, redis, celery, celerybeat), Tailwind 4/npm + vendor JS, base.html, CustomUser, ruff, pytest, CLAUDE.md.
1. **Katalog + API**: `BoatBrand`/`BoatModel`/`Deck`/`DeckImage`, modeltranslation, API upsert/bulk/grafiki, wyszukiwarka, strony marek/modeli, admin.
2. **Leady**: formularz publiczny, zdjęcia (Celery: resize/EXIF/HEIC), antyspam, API pull + ack + delete, e‑mail PL/EN.
3. **Monterzy + PWA**: grupa INSTALLER, logowanie, strona użytkownika ze zmianą hasła, manifest/SW.
4. **Produkcja**: Dockerfile.prod, nginx + HTTPS na VPS OVH, storage mediów, deploy.sh, GitHub Actions (ruff + pytest).

**Etap 2** (osobny plan): zlecenia montażu montera ze zdjęciami (aplikacja `installations`, API pull dla fabo), zamówienia montera (`orders`).

## Rozstrzygnięte

1. Produkty grupowane po marce/modelu łodzi.
2. Bez DXF — fabo wysyła wygenerowane przekoszone grafiki wzorów + opcjonalnie zdjęcia realizacji.
3. Zlecenia od monterów — etap 2.
4. PL + EN.
5. Najnowsze Tailwind, htmx, Alpine.js, Choices.js.
6. Dane bezterminowo, usuwanie na żądanie.
7. VPS OVH, własna domena — do ustalenia później.
8. Tłumaczenia EN wysyła fabo; brak EN → pokazujemy PL.
9. Marki i modele łodzi: źródłem prawdy jest fabo.
10. Monter w etapie 1: strona użytkownika ze zmianą hasła.

## Weryfikacja

- `uv run pytest` — serwisy (upsert marki/modelu/pokładu, fallback EN→PL, lead, ack, delete), API (401/403 bez klucza, idempotencja PUT, filtr `status`), uprawnienia (anonim nie widzi zdjęć leadów), i18n (URL `/en/`, e‑mail w języku leada).
- `docker compose up` → ręcznie: katalog i wyszukiwarka na telefonie (DevTools + realny telefon w LAN), lead ze zdjęciem HEIC, przełącznik języka.
- Symulacja fabo: skrypt `curl` z API key — `PUT` pokładu z grafiką, `GET` leadów, `ack`, `DELETE`.
- Lighthouse: PWA installable, mobile performance.

## Realizacja: odstępstwa od planu

- **Wyszukiwarka** bez pola `search_vector`: `unaccent` + `icontains` po marce, modelu i nazwie pokładu (PL/EN) oraz podobieństwo trigramowe (`pg_trgm`) na literówki. Przy kilkuset modelach indeks nie jest potrzebny; do dodania, gdy katalog urośnie.
- **Bulk**: `POST /api/v1/catalog/bulk/` (`brands`, `models`, `decks` w jednej transakcji) zamiast `/decks/bulk/`.
- **Kolejność zmian z fabo**: `PUT` pokładu przyjmuje `updated_at`; starsza wersja niż zapisana jest pomijana (`skipped: true`).
- **URL-e tłumaczone**: PL bez prefiksu (`/skanowanie/`), EN pod `/en/` z angielskimi ścieżkami (`/en/scan/`).
- **Fonty lokalnie** (@fontsource) zamiast Google Fonts — RODO.
- **Bez wylogowania po bezczynności** (fabo ma `AutoLogoutMiddleware`) — monter pracuje na telefonie; sesja 14 dni.
- **Polityka prywatności**: szkic treści — do uzupełnienia danymi administratora.
- **Ikony PWA i logo**: tymczasowe.

## Dodane po etapie 1

- **Lokalizacja łodzi w leadzie** (pod planowanie tras w fabo): mapa OpenStreetMap (Leaflet, lokalnie z npm) z pinezką i przyciskiem „Użyj mojej lokalizacji” (GPS telefonu). Pole opcjonalne; zapis `latitude`, `longitude`, `location_source` (gps/pin/none), `location_accuracy_m`. Współrzędne w API, adminie (link do OSM) i e-mailu do zespołu. Dostawca kafelków konfigurowalny (`MAP_TILE_URL`, `MAP_TILE_ATTRIBUTION`).
- **Polityka prywatności PL/EN** (`/polityka-prywatnosci/`, `/en/privacy-policy/`): treść w `theme/templates/pages/privacy/content_{pl,en}.html`, dane administratora z env `PRIVACY_*` (puste → widoczne „[uzupełnij]”). Sekcja `#location` o lokalizacji, link z mapy w formularzu.
- **Retencja leadów zmieniona**: do żądania usunięcia, maks. `PRIVACY_LEAD_RETENTION_YEARS` (domyślnie 3) lata od ostatniego kontaktu (w fabo).
- **Pobranie leada przez fabo = usunięcie z fabostore.** `POST …/ack/` z `{"photo_ids": [...]}`: zestaw musi się zgadzać ze zdjęciami leada (inaczej 409, nic nie usuwamy); potem usunięcie rekordu i plików. Ślad `DeletedLead(public_id, reason, deleted_at)` bez danych osobowych — ponowne ack/DELETE zwracają 204. Status `fetched` i pole `fetched_at` usunięte.
- **Lead widoczny w API dopiero po obróbce zdjęć** (`ScanLead.photos_ready_at`, ustawia `process_lead_photos`). fabo nie dostanie zdjęć z EXIF/GPS. Obróbka trzyma blokadę wiersza leada, a ack i usuwanie na nią czekają, więc nie zostają osierocone pliki. Leady z obróbką zakończoną błędem: filtr „Zdjęcia przetworzone: puste” w adminie.
- **Retencja w fabostore** (Celery Beat, codziennie): leady niepobrane przez fabo usuwane po `PRIVACY_LEAD_RETENTION_YEARS` latach od zgłoszenia; `LoginAttempt` starsze niż `LOGIN_ATTEMPT_RETENTION_DAYS` (90).
