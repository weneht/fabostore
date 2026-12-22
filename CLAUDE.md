# fabostore — wskazówki dla agentów

Backend vendeck.com: API dla fabo (klucz), API buildu strony (klucz, tylko katalog), publiczne API (tylko leady) i admin — bez stron publicznych ([docs/PLAN_API_PUBLIC.md](docs/PLAN_API_PUBLIC.md)). Układ wzorowany na `../fabo` (`app/config`, `app/apps/<moduł>`, `app/common`, `app/theme` — tylko szablony admina, maili i strony błędów).

## Zasady
- Logika w `services.py` (argumenty keyword-only, type hints, `@transaction.atomic` gdzie trzeba). Widoki i API tylko wywołują serwisy.
- Uprawnienia: wyłącznie `has_perm` / `permission_required`. Logowanie tylko do admina (konta monterów usunięte 2026-12-09 — ewentualny powrót planujemy od zera).
- `LoginRequiredMiddleware` jest globalny — widoki API dziedziczą po `apps.api.base.FaboAPIView` (fabo) albo `PublicAPIView` (vendeck.com), które mają `@login_not_required`.
- Katalog (marki, modele, pokłady, grafiki) jest tylko do odczytu w fabostore — źródłem prawdy jest fabo (API `PUT`/`DELETE`). W adminie edytowalna jest tylko publikacja.
- Pola tłumaczone (django-modeltranslation): `BoatModel.description`, `Deck.name`, `Deck.description`. Brak EN → PL.
- Teksty dla klienta (błędy walidacji API, maile) przez `gettext`/`{% translate %}`; po zmianach `makemessages` + uzupełnienie `locale/en` (i form mnogich w `locale/pl`). Język w publicznym API z `?lang=`.
- Maile o leadach (`apps/leads/emails.py`): zawsze HTML + plain text z tych samych danych (`Row`), szablony `theme/templates/leads/emails/`. Style tylko inline, układ na tabelach, kolory z tokenów repo marki, logo osadzone przez cid (`theme/email/logo.png`). `*tekst*` w msgid = wyróżnienie, tłumaczenie musi zachować gwiazdki.
- Zdjęcia leadów są prywatne (`STORAGES["private"]`), serwowane przez `common.media.serve_private_file` (API dla fabo i podgląd w adminie).
- Taski Celery uruchamiane przez `transaction.on_commit`; w testach fixture `on_commit`.
- Komentarze i commity po polsku; nazwy w kodzie po angielsku.
- Każdą zmianę wymagającą pracy po stronie fabo dopisz do `docs/DO_ZROBIENIA_W_FABO.md`.
- Każdą zmianę API aktualizuj w `docs/API_FABO.md` (API dla fabo), `docs/API_BUILD.md` (katalog dla buildu vendeck.com) albo `docs/API_PUBLIC.md` (publiczne API: tylko leady).
- Publiczne API (`/api/public/v1/`, widoki dziedziczą po `apps.api.base.PublicAPIView`): bez klucza, tylko leady (wołane z przeglądarki), CORS tylko dla vendeck.com, limit z IP. Nie dodawaj tu odczytu katalogu — wszystko, co woła przeglądarka, jest dostępne dla każdego.
- API buildu (`/api/build/v1/`, widoki dziedziczą po `apps.api.base.BuildAPIView`): klucz `BuildAPIKey` (osobny model niż klucz fabo, żadne klucze nie otwierają cudzych API), bez CORS, tylko obiekty widoczne i bez pól wewnętrznych (`external_id`, flagi, daty z fabo). Zapytania odczytu katalogu w `apps/catalog/queries.py`.
- Wyszukiwarki na vendeck.com nie obsługuje fabostore: strona generuje statyczny indeks z `catalog/` przy buildzie.
- Nie dodawaj stron publicznych ani frontendu (Tailwind, htmx, Alpine) — wygląd i formularze są na vendeck.com (`~/dev/html/html-vendeck`).

## Komendy
- Testy: `cd app && uv run pytest -q` (baza DEV na localhost:5434)
- Lint: `uv run ruff check app && uv run ruff format app`
- Tłumaczenia: `docker compose exec app python manage.py makemessages -l en -l pl --ignore=.venv --no-obsolete` (gettext jest w kontenerze)
