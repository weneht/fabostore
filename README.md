# fabostore

Publiczny katalog pokładów do łodzi (PL/EN, mobile first, PWA) z formularzem „Zamów skanowanie” i API dla aplikacji fabo.

- Plan i decyzje: [docs/PLAN.md](docs/PLAN.md)
- Styl wizualny: [docs/STYLE.md](docs/STYLE.md) — nagłówek, stopka, tokeny i fonty generuje strona vendeck.com (`npm run export:fabostore` w `~/dev/html/html-vendeck`)
- Zmiany wymagane po stronie fabo: [docs/DO_ZROBIENIA_W_FABO.md](docs/DO_ZROBIENIA_W_FABO.md)
- API dla fabo (katalog, leady): [docs/API_FABO.md](docs/API_FABO.md)
- Publiczne API dla vendeck.com (katalog, wyszukiwarka): [docs/API_PUBLIC.md](docs/API_PUBLIC.md); przejście na sam backend: [docs/PLAN_API_PUBLIC.md](docs/PLAN_API_PUBLIC.md)

## Stack

Django 6 · PostgreSQL 17 · DRF (+ drf-spectacular, klucze API) · Celery + Redis · htmx · Alpine.js · Tailwind 4 · Choices.js · uv · Docker Compose.

## Uruchomienie DEV

```bash
cp .env.dev-sample .env.dev
npm install && npm run vendor:js && npm run build   # CSS, htmx, Alpine, Choices, Leaflet
docker compose up -d                                # app :8200, db :5434, redis :6381, celery, celerybeat
docker compose exec app python manage.py createsuperuser
```

- Aplikacja: http://localhost:8200 (EN: `/en/`), admin: `/admin/`, dokumentacja API (admin): `/api/docs/`
- CSS w trybie watch: `npm run dev:css`
- Klucz API dla fabo: admin → *API Key permissions* → dodaj (klucz pokazuje się raz).
- Tłumaczenia (gettext jest w kontenerze):
  ```bash
  docker compose exec app python manage.py makemessages -l en -l pl --ignore=.venv --no-obsolete
  docker compose exec app python manage.py compilemessages --ignore=.venv
  ```

## Testy i lint

```bash
cd app && uv run pytest -q          # wymaga działającej bazy DEV (localhost:5434) i skompilowanych .mo
uv run ruff check app && uv run ruff format app
```

## Konta monterów

Admin → Użytkownicy → *Dodaj*: konto trafia do grupy `INSTALLER`, monter dostaje e-mail z linkiem do ustawienia hasła. Akcje na liście: ponowne wysłanie linku, odblokowanie konta.

## Produkcja (VPS, api.vendeck.com)

Pierwsze wdrożenie krok po kroku (VPS, DNS, certyfikat, `.env.prod`, weryfikacja, strona vendeck.com): [docs/WDROZENIE_API.md](docs/WDROZENIE_API.md); konfiguracja fabo: [docs/WDROZENIE_FABO.md](docs/WDROZENIE_FABO.md).

Kolejne wdrożenia: `./deploy.sh` (pull, build CSS, obrazy, migracje, grupy uprawnień).
HSTS jest włączony (`SECURE_HSTS_SECONDS`) — przeglądarka, która raz go zobaczy, nie wejdzie na domenę po HTTP; certyfikat odnawia certbot w `docker-compose.prod.yml`.
nginx przepuszcza do aplikacji tylko `/api/`, `/admin/`, zdjęcia leadów w adminie i `/healthz/`; reszta → 301 na vendeck.com.

Media: `/srv/www/fabostore/media` (publiczne grafiki katalogu) i `/srv/www/fabostore/private` (zdjęcia leadów, tylko przez API/admina). Alternatywnie S3 (`MEDIA_STORAGE=s3`).
