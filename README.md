# fabostore

Backend strony vendeck.com: publiczne API katalogu pokładów i formularza skanowania/wyceny (leady), API dla aplikacji fabo i panel admina. Strony (katalog, wyszukiwarka, formularze) wyświetla vendeck.com.

- Plan i decyzje: [docs/PLAN_API_PUBLIC.md](docs/PLAN_API_PUBLIC.md) (backend dla vendeck.com); pierwotny plan: [docs/PLAN.md](docs/PLAN.md)
- Zmiany wymagane po stronie fabo: [docs/DO_ZROBIENIA_W_FABO.md](docs/DO_ZROBIENIA_W_FABO.md)
- API dla fabo (katalog, leady): [docs/API_FABO.md](docs/API_FABO.md)
- API buildu strony (katalog, klucz): [docs/API_BUILD.md](docs/API_BUILD.md); publiczne API (tylko leady): [docs/API_PUBLIC.md](docs/API_PUBLIC.md); przejście na sam backend: [docs/PLAN_API_PUBLIC.md](docs/PLAN_API_PUBLIC.md)

## Stack

Django 6 · PostgreSQL 17 · DRF (+ drf-spectacular, klucze API, django-cors-headers) · Celery + Redis · uv · Docker Compose.

## Uruchomienie DEV

```bash
cp .env.dev-sample .env.dev
docker compose up -d     # app :8200, db :5434, redis :6381, celery, celerybeat
docker compose exec app python manage.py createsuperuser
```

- Admin: http://localhost:8200/admin/, publiczne API (leady): `/api/public/v1/`, API buildu (klucz): `/api/build/v1/`, dokumentacja API (admin): `/api/docs/`
- Strona vendeck.com lokalnie (`npm run dev` w `~/dev/html/html-vendeck`, :8080) korzysta z tego API.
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

## Konta

Logowanie tylko do admina (e-mail + hasło). Konta zakłada superuser w adminie → Użytkownicy → *Dodaj*; uprawnienia przez grupy i uprawnienia Django.

## Produkcja (VPS, api.vendeck.com)

Pierwsze wdrożenie krok po kroku (VPS, DNS, certyfikat, `.env.prod`, weryfikacja, strona vendeck.com): [docs/WDROZENIE_API.md](docs/WDROZENIE_API.md); konfiguracja fabo: [docs/WDROZENIE_FABO.md](docs/WDROZENIE_FABO.md).

Kolejne wdrożenia: `./deploy.sh` (pull, obrazy, migracje).
HSTS jest włączony (`SECURE_HSTS_SECONDS`) — przeglądarka, która raz go zobaczy, nie wejdzie na domenę po HTTP; certyfikat wystawia i odnawia Caddy na VPS.
Caddy przepuszcza publicznie tylko `/api/public/`, `/api/build/`, `/api/v1/`, `/healthz/` i `/media/`; `/admin/` i `/api/docs/` są dostępne tylko z tailnetu (osobny adres), reszta → 301 na vendeck.com. Konfiguracja: `deploy/caddy/fabostore.caddy`.

Media: `/srv/www/fabostore/media` (publiczne grafiki katalogu) i `/srv/www/fabostore/private` (zdjęcia leadów, tylko przez API/admina). Alternatywnie S3 (`MEDIA_STORAGE=s3`).
