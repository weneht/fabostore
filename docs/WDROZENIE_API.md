# Wdrożenie api.vendeck.com (fabostore) i przełączenie vendeck.com

Instrukcja krok po kroku dla pierwszego wdrożenia produkcyjnego: VPS OVH, subdomena `api.vendeck.com`, certyfikat Let's Encrypt, fabostore, strona vendeck.com z katalogiem z API. Konfiguracja po stronie fabo: [WDROZENIE_FABO.md](WDROZENIE_FABO.md).

Stan na 2026-12-09:
- fabostore nie działał produkcyjnie (`products.vendeck.com` rozwiązuje się tylko przez wildcard DNS na serwer kei.pl) — nie ma czego przekierowywać ani migrować.
- Repo fabostore (`github.com/weneht/fabostore`) ma lokalny pierwszy commit, jeszcze niewypchnięty; `deploy.sh` na VPS robi `git pull origin main`.
- nginx (`nginx/templates/default.conf.template`) przepuszcza do aplikacji tylko `/api/`, `/admin/`, zdjęcia leadów w adminie i `/healthz/`; reszta → 301 na `https://vendeck.com/`, `robots.txt` = `Disallow: /`.

Oznaczenia: `<IP_VPS>`, `<EMAIL>` itd. — wartości do podstawienia. Polecenia na VPS wykonuj w katalogu repo (np. `~/fabostore`), jako użytkownik z dostępem do Dockera.

---

## 0. Co musisz mieć

| | |
|---|---|
| VPS OVH | publiczny IPv4, dostęp SSH z `sudo`; Ubuntu 24.04 lub Debian 12 (polecenia niżej są dla nich) |
| DNS | dostęp do strefy `vendeck.com` w panelu kei.pl |
| GitHub | dostęp do repo `weneht/fabostore` (z VPS — klucz wdrożeniowy) |
| SMTP | serwer, port, login, hasło, adres nadawcy z SPF/DKIM — [KONFIGURACJA_VENDECK.md](KONFIGURACJA_VENDECK.md) |
| Adresy | e-mail dla Let's Encrypt (powiadomienia o wygasaniu), adresy dla powiadomień o leadach |

## 1. Repo fabostore na GitHubie (na Macu)

1. Wypchnij repo (pierwszy commit jest lokalnie od 2026-12-09; sekrety `.env*` i `_DRAFT.md` są w `.gitignore`):
   ```bash
   cd ~/dev/django/fabostore && git push -u origin main
   ```
2. Na GitHubie sprawdź, czy przeszło CI (`.github/workflows/ci.yml`: ruff, tłumaczenia, migracje, testy).

## 2. Przygotowanie VPS (raz)

1. Aktualizacja i narzędzia:
   ```bash
   sudo apt update && sudo apt -y upgrade
   sudo apt -y install git curl dnsutils ca-certificates ufw
   ```
2. Docker Engine z wtyczką Compose (oficjalny skrypt Dockera):
   ```bash
   curl -fsSL https://get.docker.com | sudo sh
   sudo usermod -aG docker $USER   # wyloguj się i zaloguj ponownie
   docker compose version          # musi działać bez sudo
   ```
3. Node.js LTS (≥ 20) — `deploy.sh` buduje CSS na hoście (`npm ci && npm run build`):
   ```bash
   curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
   sudo apt -y install nodejs && node -v
   ```
4. Zapora — tylko SSH, HTTP (ACME i przekierowanie) i HTTPS:
   ```bash
   sudo ufw allow OpenSSH && sudo ufw allow 80/tcp && sudo ufw allow 443/tcp
   sudo ufw enable && sudo ufw status
   ```
   Jeśli w panelu OVH jest włączony firewall sieciowy (Network Firewall) — te same porty tam.
   Uwaga: Docker publikuje porty z pominięciem ufw; na VPS publikowane są tylko 80 i 443 (nginx), baza i Redis nie mają portów na zewnątrz.
5. Klucz wdrożeniowy do GitHuba (tylko odczyt):
   ```bash
   ssh-keygen -t ed25519 -C "fabostore-vps" -f ~/.ssh/fabostore_deploy -N ""
   cat ~/.ssh/fabostore_deploy.pub
   ```
   GitHub → repo `fabostore` → Settings → Deploy keys → Add deploy key (bez „Allow write access”) → wklej klucz.
   ```bash
   cat >> ~/.ssh/config <<'EOF'
   Host github.com
     IdentityFile ~/.ssh/fabostore_deploy
     IdentitiesOnly yes
   EOF
   git clone git@github.com:weneht/fabostore.git ~/fabostore
   ```
   `deploy.sh` robi `git pull origin main` — zdalny adres z klonu przez SSH wystarczy.

## 3. DNS: rekord `api.vendeck.com` (panel kei.pl)

1. Odczytaj IPv4 VPS (panel OVH albo na VPS: `curl -4 -s https://ifconfig.co`).
2. W strefie `vendeck.com` dodaj rekord: **typ `A`, nazwa `api`, wartość `<IP_VPS>`**, TTL np. 300 (5 min) na czas wdrożenia.
   - Strefa ma wildcard `*.vendeck.com` → `94.152.10.77`; rekord `api` ma przed nim pierwszeństwo — wildcardu nie ruszaj (obsługuje inne subdomeny na kei.pl).
   - `AAAA` dodaj tylko, jeśli VPS ma działające IPv6.
3. Sprawdź (z Maca albo VPS) — wszystkie trzy mają zwrócić `<IP_VPS>`:
   ```bash
   dig +short A api.vendeck.com @ns1.kei.pl
   dig +short A api.vendeck.com @1.1.1.1
   dig +short A api.vendeck.com @8.8.8.8
   ```
   Dopóki publiczne resolvery zwracają `94.152.10.77`, nie przechodź do certyfikatu (Let's Encrypt zapyta o domenę i trafi na kei.pl). Przy TTL wildcardu z cache może to potrwać do kilku godzin.

## 4. Konfiguracja `.env.prod` (na VPS)

```bash
cd ~/fabostore
cp .env.prod-sample .env.prod
chmod 600 .env.prod
python3 -c "import secrets; print(secrets.token_urlsafe(50))"   # → SECRET_KEY
python3 -c "import secrets; print(secrets.token_urlsafe(24))"   # → hasło bazy
nano .env.prod
```

Uzupełnij:

| Zmienna | Wartość |
|---|---|
| `SECRET_KEY` | wygenerowany wyżej |
| `SQL_PASSWORD` i `POSTGRES_PASSWORD` | **to samo** wygenerowane hasło |
| `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `SITE_URL`, `DOMAIN` | już ustawione na `api.vendeck.com` — zostaw |
| `SECURE_HSTS_SECONDS` | **na start `300`**; po pomyślnym wdrożeniu `31536000` (krok 10) |
| `CORS_ALLOWED_ORIGINS` | `https://vendeck.com https://www.vendeck.com` — zostaw |
| `CERTBOT_EMAIL` | `<EMAIL>` |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | dane SMTP |
| `LEAD_NOTIFY_EMAILS` | adresy zespołu (spacje) — powiadomienia o leadach i alert limitu |
| `LEAD_REPLY_TO` | dokąd idą odpowiedzi klientów (puste = `vendeck@aquavendo.com`) |
| `MEDIA_STORAGE` | `local` (grafiki w `/srv/www/fabostore/`) albo `s3` + pola `S3_*` |
| `PRIVACY_*` | bez znaczenia dla API (strony fabostore są wyłączone w nginx) — mogą zostać puste |

## 5. Certyfikat Let's Encrypt (pierwszy raz)

nginx nie wystartuje bez pliku certyfikatu, więc pierwszy certyfikat pobiera certbot w trybie `standalone` — **przed pierwszym `deploy.sh`, gdy port 80 jest wolny**.

1. Próba na serwerze testowym Let's Encrypt (nie zużywa limitów):
   ```bash
   cd ~/fabostore && mkdir -p certbot/conf certbot/www
   docker run --rm -p 80:80 \
     -v "$PWD/certbot/conf:/etc/letsencrypt" -v "$PWD/certbot/www:/var/www/certbot" \
     certbot/certbot certonly --standalone -d api.vendeck.com \
     --email <EMAIL> --agree-tos --no-eff-email --dry-run
   ```
   Oczekiwane: `The dry run was successful.` Błąd `Connection refused`/`Timeout` → port 80 zablokowany (ufw, firewall OVH) albo DNS jeszcze wskazuje na kei.pl (krok 3).
2. Właściwy certyfikat — to samo polecenie **bez `--dry-run`**. Pliki: `certbot/conf/live/api.vendeck.com/{fullchain,privkey}.pem`.
3. Odnawianie jest automatyczne: kontener `certbot` co 12 h robi `certbot renew --webroot` (przez działający nginx), a nginx co 12 h przeładowuje konfigurację. Tryb `standalone` z pierwszego pobrania jest nadpisywany przez `--webroot` przy pierwszym odnowieniu. Test odnowienia — w kroku 7.

## 6. Pierwsze wdrożenie fabostore

```bash
cd ~/fabostore && ./deploy.sh
```
Skrypt: `git pull`, katalogi na media (`/srv/www/fabostore/`), build CSS, `docker compose -f docker-compose.prod.yml up -d --build`, czeka na migracje, zakłada grupy uprawnień.

Potem:
```bash
COMPOSE="docker compose -f docker-compose.prod.yml"
$COMPOSE ps                                    # wszystkie usługi Up, app „healthy” (do 2 min)
$COMPOSE exec app python manage.py createsuperuser
```

## 7. Sprawdzenie API i certyfikatu

Z Maca (albo dowolnego komputera):
```bash
A=https://api.vendeck.com
curl -s $A/healthz/                                              # {"status": "ok", …}
curl -sI $A/ | grep -i '^location'                               # https://vendeck.com/
curl -s $A/robots.txt                                            # Disallow: /
curl -sI $A/api/public/v1/brands/?lang=pl | grep -iE '^HTTP|cache-control|etag'   # 200, public, max-age=300
curl -s "$A/api/public/v1/leads/config/?lang=pl" | head -c 200; echo              # {"form_token": …}
curl -sI -H 'Origin: https://vendeck.com' "$A/api/public/v1/search/?q=ba" | grep -i access-control-allow-origin   # https://vendeck.com
curl -sI -H 'Origin: https://evil.example' "$A/api/public/v1/search/?q=ba" | grep -ic access-control-allow-origin # 0
curl -s -o /dev/null -w '%{http_code}\n' $A/api/v1/leads/        # 403 (bez klucza)
curl -sI $A/api/public/v1/brands/ | grep -i strict-transport     # max-age=300 (na start)
```
W przeglądarce: `https://api.vendeck.com/admin/` → logowanie superuserem.

Test odnowienia certyfikatu (przez działający nginx):
```bash
$COMPOSE run --rm --entrypoint certbot certbot renew --dry-run --webroot -w /var/www/certbot
```
Oczekiwane: `Congratulations, all simulated renewals succeeded`.

## 8. Integracja z fabo

1. Admin fabostore → **API Key permissions → Add** → nazwa np. `fabo-prod` → zapisz. **Klucz jest pokazany tylko raz** — przekaż go osobie konfigurującej fabo bezpiecznym kanałem (menedżer haseł, nie e-mail/czat).
2. Konfiguracja fabo — [WDROZENIE_FABO.md](WDROZENIE_FABO.md) (adres API, klucz, pełna synchronizacja katalogu).
3. Po synchronizacji sprawdź katalog:
   ```bash
   curl -s "https://api.vendeck.com/api/public/v1/catalog/?lang=pl" | python3 -c "import json,sys; d=json.load(sys.stdin); print(len(d['brands']), 'marek,', sum(len(b['models']) for b in d['brands']), 'modeli')"
   ```
   Liczby powinny odpowiadać opublikowanym markom i modelom w fabo (z pokładem gotowym do pokazania — reguły: [API_FABO.md §2.3](API_FABO.md)).

## 9. Wdrożenie strony vendeck.com (na Macu)

Dopiero gdy katalog z kroku 8 ma dane — strony marek i modeli powstają w buildzie z tego katalogu.

```bash
cd ~/dev/html/html-vendeck
grep '^api:' src/data/site.yaml                 # api: https://api.vendeck.com/api/public/v1
CATALOG_REQUIRED=1 npm run build                 # „Katalog: N marek, M modeli, grafiki: K …”; build bez błędów
npm run preview                                  # http://localhost:8080 — przegląd, potem Ctrl+C
DRY_RUN=1 npm run deploy                         # lista plików do wysłania
npm run deploy
```

Sprawdzenie na `https://vendeck.com`:
1. Strona główna: wyszukiwarka zwraca łodzie z katalogu; „nie znaleziono” prowadzi do formularza.
2. `/katalog/` → marka → model: grafiki pokładów z dopiskiem „Wizualizacja poglądowa”, przełączanie wariantów.
3. `/skanowanie/`: mapa się ładuje, „Użyj mojej lokalizacji” na telefonie pyta o zgodę, wysłanie testowego zgłoszenia → podziękowanie, mail do klienta i powiadomienie do zespołu.
4. `/en/quote/`: wersja EN bez sekcji skanowania.
5. Zgłoszenie testowe usuń w adminie fabostore (albo niech fabo je pobierze i potwierdzi — krok z [WDROZENIE_FABO.md](WDROZENIE_FABO.md)).

**Ważne:** strony katalogu na vendeck.com są statyczne. Nowe łodzie i pokłady z fabo pojawiają się na stronie dopiero po kolejnym `npm run deploy` strony (wyszukiwarka widzi je od razu i do czasu przebudowy kieruje do formularza z wpisaną łodzią).

## 10. Po wdrożeniu

1. Po kilku dniach bez problemów z HTTPS: w `.env.prod` `SECURE_HSTS_SECONDS=31536000`, potem `docker compose -f docker-compose.prod.yml up -d` (przeładowanie zmiennych) i `curl -sI https://api.vendeck.com/healthz/ | grep -i strict` → `max-age=31536000`.
2. TTL rekordu `api` w kei.pl podnieś do zwykłej wartości (np. 3600).
3. Kopie zapasowe bazy (`fabostore_postgres_data`) i katalogu `/srv/www/fabostore/` — w repo nie ma skonfigurowanych; do ustalenia (np. snapshot VPS w OVH + `pg_dump` z crona).
4. Etap 5 planu ([PLAN_API_PUBLIC.md](PLAN_API_PUBLIC.md)) — usunięcie stron, szablonów i kont monterów z kodu fabostore.

## Typowe problemy

| Objaw | Przyczyna / co zrobić |
|---|---|
| certbot: `Timeout during connect` | port 80 zamknięty (ufw / firewall OVH) albo DNS wskazuje na kei.pl — krok 3 |
| nginx się restartuje, w logach `cannot load certificate` | brak certyfikatu — krok 5 przed `deploy.sh`; `$COMPOSE logs nginx` |
| `400 Bad Request` z Django | `DJANGO_ALLOWED_HOSTS` nie zawiera `api.vendeck.com` |
| wyszukiwarka na vendeck.com nie działa, w konsoli błąd CORS | `CORS_ALLOWED_ORIGINS` w `.env.prod` bez `https://vendeck.com`; po zmianie `$COMPOSE up -d` |
| formularz nie wysyła, w konsoli `POST …/leads/` → 403 | to samo — formularz sprawdza nagłówek `Origin` względem `CORS_ALLOWED_ORIGINS` |
| formularz: 429 dla wszystkich | limity liczone z IP z nginx (ostatni wpis `X-Forwarded-For`); jeśli przed VPS pojawi się dodatkowe proxy/CDN (np. Cloudflare), trzeba zmienić `get_client_ip` i `NUM_PROXIES` |
| build strony: `Katalog: API niedostępne` | API nie odpowiada z Maca — krok 7; `CATALOG_REQUIRED=1` celowo przerywa deploy |
