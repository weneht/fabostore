# fabostore — wskazówki dla agentów

Projekt wzorowany na `../fabo` (układ `app/config`, `app/apps/<moduł>`, `app/common`, `app/theme`).

## Zasady
- Logika w `services.py` (argumenty keyword-only, type hints, `@transaction.atomic` gdzie trzeba). Widoki i API tylko wywołują serwisy.
- Uprawnienia: wyłącznie `has_perm` / `permission_required`; grupy to pakiety uprawnień w `apps/users/permission_groups.py`.
- `LoginRequiredMiddleware` jest globalny — każdy widok publiczny musi mieć `@login_not_required` (API: dziedziczyć po `apps.api.base.FaboAPIView`).
- Katalog (marki, modele, pokłady, grafiki) jest tylko do odczytu w fabostore — źródłem prawdy jest fabo (API `PUT`/`DELETE`). W adminie edytowalna jest tylko publikacja.
- Pola tłumaczone (django-modeltranslation): `BoatModel.description`, `Deck.name`, `Deck.description`. Brak EN → PL.
- Teksty UI w szablonach przez `{% translate %}`; po zmianach `makemessages` + uzupełnienie `locale/en` (i form mnogich w `locale/pl`).
- Zdjęcia leadów są prywatne (`STORAGES["private"]`), serwowane przez `common.media.serve_private_file`.
- Taski Celery uruchamiane przez `transaction.on_commit`; w testach fixture `on_commit`.
- Komentarze i commity po polsku; nazwy w kodzie po angielsku.
- Każdą zmianę wymagającą pracy po stronie fabo dopisz do `docs/DO_ZROBIENIA_W_FABO.md`.
- Każdą zmianę API aktualizuj w `docs/API_FABO.md` (API dla fabo) albo `docs/API_PUBLIC.md` (publiczne API dla vendeck.com).
- Publiczne API (`/api/public/v1/`, widoki dziedziczą po `apps.api.base.PublicAPIView`): bez klucza, CORS tylko dla vendeck.com, limit z IP, tylko obiekty widoczne i bez pól wewnętrznych (`external_id`, flagi, daty z fabo). Zapytania odczytu katalogu w `apps/catalog/queries.py`.
- Kierunek projektu: fabostore staje się samym backendem (API + admin) — [docs/PLAN_API_PUBLIC.md](docs/PLAN_API_PUBLIC.md). Nie rozwijaj stron publicznych.
- Wygląd = vendeck.com. Pliki `app/theme/templates/vendeck/`, `app/theme/static_src/vendeck/`, `app/theme/vendeck_brand.py`, `static/js/vendeck-nav.js`, `static/js/alpine-focus.min.js`, fonty Inter Tight i ikony w `static/img/` są GENEROWANE z repozytorium marki (`npm run export:fabostore`) — nie edytuj ich tutaj. Opis: `docs/STYLE.md`.
- Kolory tylko z tokenów (`navy`, `brand`, `paper`, `muted`, `line`…) — bez HEX i bez domyślnej palety Tailwinda.

## Komendy
- Testy: `cd app && uv run pytest -q` (baza DEV na localhost:5434)
- Lint: `uv run ruff check app && uv run ruff format app`
- CSS: `npm run build` / `npm run dev:css`
