# Wdrożenie api.vendeck.com (fabostore) i przełączenie vendeck.com

Instrukcja pierwszego wdrożenia produkcyjnego na **VPS OVH, na którym już działają inne aplikacje** (portal Portowej, wędzarnia) za wspólnym Caddy. fabostore jest kolejną aplikacją: tylko dopisujemy, nie ruszamy istniejącej konfiguracji (SSH tylko przez Tailscale, ufw, Docker, aktualizacje systemu — już są). Konfiguracja po stronie fabo: [WDROZENIE_FABO.md](WDROZENIE_FABO.md).

Zbiorczy plan wdrożenia (fabostore + fabo + strona), podział ról i statusy: repo marki, `99_archiwum/09_wdrozenie-2026-12/instrukcja.md` (zarchiwizowane 2026-12-18 po udanym wdrożeniu).

Stan: 2026-12-15 (Caddy zamiast nginx i certbota; wcześniejsza wersja zakładała czysty serwer).

## Jak to działa

```
internet ──80/443──> Caddy (host) ──127.0.0.1:8100──> app (gunicorn, kontener) ── db, redis, celery (sieć Dockera "fabostore")
tailnet ──8446────> Caddy ── tylko /admin/, /static/ ──┘
```

- **Caddy** (usługa systemd na VPS) robi HTTPS (Let's Encrypt dla `api.vendeck.com`, certyfikat Tailscale dla adresu administratora), filtr ścieżek, `/media/` i prywatne zdjęcia leadów (zamiast nginxowego `X-Accel-Redirect`). Konfiguracja: [../deploy/caddy/fabostore.caddy](../deploy/caddy/fabostore.caddy).
- **Publicznie** (api.vendeck.com): `/api/public/`, `/api/build/`, `/api/v1/`, `/healthz/`, `/media/`; `/admin/` i `/api/docs/` → 404; reszta → 301 na vendeck.com; `robots.txt` blokuje indeksowanie.
- **Administrator**: tylko z tailnetu, `https://panel-portowa5.tailefea3.ts.net:8446/admin/` (jak panel portalu).
- **Kontenery** są bez roota (`user: fabostore`), `read_only`, `cap_drop: ALL`, z limitami pamięci; ich zapora (`fabostore-fw.sh`) odcina tailnet i sieci prywatne.
- **Dane** w `/srv/www/fabostore/{static,media,private}`; kopia nocna w `/srv/fabostore-kopie` (root).

Oznaczenia: `<EMAIL>` itd. — wartości do podstawienia. Polecenia na VPS wykonuj jako `dev-weneht` (sudo bez hasła), przez `ssh avvps` (Tailscale).

---

## 0. Co musisz mieć

| | |
|---|---|
| VPS OVH | już jest (Ubuntu 26.04, 2 vCPU, 3,8 GB RAM, Docker, Caddy), dostęp przez Tailscale |
| DNS | dostęp do strefy `vendeck.com` w panelu kei.pl |
| GitHub | dostęp do repo `weneht/fabostore` (z VPS — klucz wdrożeniowy) |
| SMTP | serwer, port, login, hasło, adres nadawcy z SPF/DKIM/DMARC — [KONFIGURACJA_VENDECK.md](KONFIGURACJA_VENDECK.md) |
| Adresy | adresy dla powiadomień o leadach i o błędach aplikacji |

## 1. Repo fabostore na GitHubie (na Macu)

1. Wypchnij zmiany (sekrety `.env*` i `_DRAFT.md` są w `.gitignore`): `git push origin main`.
2. Sprawdź CI (`.github/workflows/ci.yml`: ruff, tłumaczenia, migracje, testy) — ma być zielone.

## 2. Przygotowanie VPS (raz)

1. **Odczyt stanu** (nic nie zmienia): `docker ps`, `free -m`, `df -h`, `sudo ss -tlnp`, `sudo ufw status`, `sudo systemctl status caddy`. Wolny RAM po portalu i wędzarni: ok. 2,9 GB.
2. **Swap 2 GB** (VPS nie ma swapa, a fabostore potrzebuje ok. 1–1,3 GB; limity pamięci kontenerów są w compose):
   ```bash
   sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
   echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
   echo 'vm.swappiness=10' | sudo tee /etc/sysctl.d/99-swap.conf && sudo sysctl --system
   free -m
   ```
3. **Klucz wdrożeniowy do GitHuba** (tylko odczyt):
   ```bash
   ssh-keygen -t ed25519 -C "fabostore-vps" -f ~/.ssh/fabostore_deploy -N ""
   cat ~/.ssh/fabostore_deploy.pub
   ```
   GitHub → repo `fabostore` → Settings → Deploy keys → Add (bez „Allow write access”). Potem:
   ```bash
   cat >> ~/.ssh/config <<'EOF'
   Host github.com
     IdentityFile ~/.ssh/fabostore_deploy
     IdentitiesOnly yes
   EOF
   sudo install -d -o dev-weneht -g dev-weneht /opt/fabostore
   git clone git@github.com:weneht/fabostore.git /opt/fabostore
   ```
4. **Instalacja** (użytkownik systemowy `fabostore`, katalogi danych, ACL dla Caddy, sieć Dockera, zapora kontenerów, kopia nocna):
   ```bash
   cd /opt/fabostore && sudo deploy/install.sh
   ```
   Skrypt można uruchamiać ponownie. Nie rusza Caddyfile, ufw ani pliku ze zmiennymi.

## 3. DNS: rekord `api.vendeck.com` (panel kei.pl)

1. Adres VPS: `57.129.168.30`.
2. W strefie `vendeck.com` dodaj: **typ `A`, nazwa `api`, wartość `57.129.168.30`**, TTL 300 na czas wdrożenia.
   - Strefa ma wildcard `*.vendeck.com` → `94.152.10.77` (kei.pl); rekord `api` ma przed nim pierwszeństwo — wildcardu nie ruszaj.
   - `AAAA` tylko jeśli VPS ma działające IPv6; `CNAME` nie.
3. Sprawdź — wszystkie trzy mają zwrócić `57.129.168.30`:
   ```bash
   dig +short A api.vendeck.com @ns1.kei.pl
   dig +short A api.vendeck.com @1.1.1.1
   dig +short A api.vendeck.com @8.8.8.8
   ```
   Dopóki publiczne resolvery zwracają `94.152.10.77`, nie przeładowuj Caddy z blokiem `api.vendeck.com` (Let's Encrypt trafiłby na kei.pl).

## 4. Zmienne środowiskowe (na VPS)

```bash
sudo install -m 640 -o root -g docker /opt/fabostore/.env.prod-sample /etc/fabostore/fabostore.env
python3 -c "import secrets; print(secrets.token_urlsafe(50))"   # → SECRET_KEY
python3 -c "import secrets; print(secrets.token_urlsafe(24))"   # → hasło bazy
sudoedit /etc/fabostore/fabostore.env
```

Listy (hosty, adresy e-mail, domeny CORS) rozdzielamy **spacjami**, nie przecinkami. Uzupełnij:

| Zmienna | Wartość |
|---|---|
| `SECRET_KEY` | wygenerowany wyżej |
| `SQL_PASSWORD` i `POSTGRES_PASSWORD` | **to samo** wygenerowane hasło |
| `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `SITE_URL` | już ustawione (api.vendeck.com i adres administratora w tailnecie) — zostaw |
| `SECURE_HSTS_SECONDS` | **na start `300`**; po kilku dniach `31536000` (krok 10) |
| `CORS_ALLOWED_ORIGINS` | `https://vendeck.com https://www.vendeck.com` — zostaw |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS` (587) albo `EMAIL_USE_SSL` (465), `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | dane SMTP; `EMAIL_USE_SSL` dopisz, jeśli port 465 |
| `LEAD_NOTIFY_EMAILS` | adresy zespołu — powiadomienia o leadach i alert limitu |
| `ADMINS` | adresy dla maili o błędach aplikacji i zadań Celery; ten sam błąd najwyżej raz na 15 min |
| `LEAD_REPLY_TO` | dokąd idą odpowiedzi klientów (puste = `vendeck@aquavendo.com`) |
| `MEDIA_STORAGE` | `local` (grafiki w `/srv/www/fabostore/`) albo `s3` + pola `S3_*` |
| `PRIVACY_LEAD_RETENTION_YEARS` | zostaw `3` |

Sekrety zapisz w menedżerze haseł; nie wklejaj ich do czatu ani do repo.

## 5. Caddy i zapora

1. Kopia i dopisanie bloków (jeden plik, dwa bloki + fragment wspólny):
   ```bash
   sudo cp /etc/caddy/Caddyfile /etc/caddy/Caddyfile.bak-$(date +%Y%m%d)-fabostore
   cat /opt/fabostore/deploy/caddy/fabostore.caddy | sudo tee -a /etc/caddy/Caddyfile >/dev/null
   sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
   ```
2. Reguła ufw dla administratora (tylko z tailnetu):
   ```bash
   sudo ufw allow in on tailscale0 to any port 8446 proto tcp comment 'fabostore admin z tailnetu'
   ```
3. Przeładowanie Caddy **po** pierwszym `deploy.sh` (krok 6) i po tym, jak DNS wskazuje VPS (krok 3): `sudo systemctl reload caddy`. Potem sprawdź, że portal i wędzarnia działają jak przed.

## 6. Pierwsze wdrożenie fabostore

```bash
cd /opt/fabostore && ./deploy.sh
```
Skrypt: `git pull`, `docker compose up -d --build`, czekanie na migracje (robi je entrypoint kontenera `app`). Grup uprawnień nie ma — admin obsługuje superuser.

```bash
cd /opt/fabostore
export FABOSTORE_UID=$(id -u fabostore) FABOSTORE_GID=$(id -g fabostore)
COMPOSE="docker compose -f docker-compose.prod.yml"
$COMPOSE ps                                          # wszystkie usługi Up, app „healthy” (do 2 min)
$COMPOSE exec app python manage.py createsuperuser
```
Admin: z urządzenia w tailnecie `https://panel-portowa5.tailefea3.ts.net:8446/admin/`.

## 7. Sprawdzenie API i certyfikatu

Z Maca (albo dowolnego komputera):
```bash
A=https://api.vendeck.com
curl -s $A/healthz/                                              # {"status": "ok", …}
curl -sI $A/ | grep -i '^location'                               # https://vendeck.com/
curl -s $A/robots.txt                                            # Disallow: /
curl -s -o /dev/null -w '%{http_code}\n' $A/admin/               # 404 (admin tylko z tailnetu)
curl -s -o /dev/null -w '%{http_code}\n' $A/api/docs/            # 404
curl -s "$A/api/public/v1/leads/config/?lang=pl" | head -c 200; echo              # {"form_token": …}
curl -sI -H 'Origin: https://vendeck.com' "$A/api/public/v1/leads/config/" | grep -i access-control-allow-origin   # https://vendeck.com
curl -sI -H 'Origin: https://evil.example' "$A/api/public/v1/leads/config/" | grep -ic access-control-allow-origin # 0
curl -s -o /dev/null -w '%{http_code}\n' $A/api/v1/leads/                 # 403 (bez klucza fabo)
curl -s -o /dev/null -w '%{http_code}\n' "$A/api/build/v1/catalog/?lang=pl"  # 403 (bez klucza buildu)
curl -s -o /dev/null -w '%{http_code}\n' "$A/api/public/v1/search/?q=ba"    # 404 (wyszukiwarka jest statyczna na stronie)
curl -sI $A/api/public/v1/leads/config/ | grep -i strict-transport         # max-age=300 (na start)
```
Z tailnetu: logowanie na `https://panel-portowa5.tailefea3.ts.net:8446/admin/` (poza tailnetem połączenie jest zrywane).

**Zdjęcie leada** (zastępuje nginxowy `X-Accel-Redirect`, test po kroku 4.1 planu wdrożenia): zdjęcie otwiera się w adminie przez tailnet, odpowiedź nie zawiera nagłówka `X-Accel-Redirect`, a bez zalogowania zdjęcie jest niedostępne; fabo pobiera zdjęcie przez `GET /api/v1/leads/<id>/photos/<id>/` z kluczem.

**Certyfikat** odnawia Caddy sam; sprawdzenie: `sudo journalctl -u caddy --since "1 hour ago" | grep -i "api.vendeck.com"` oraz `curl -sv https://api.vendeck.com/healthz/ 2>&1 | grep -i "expire date"`.

**Poczta:** `$COMPOSE exec app python manage.py sendtestemail <EMAIL>` — mail w skrzynce, nie w spamie (SPF/DKIM w nagłówkach).

## 8. Integracja z fabo

1. Admin fabostore (tailnet) → **API Key permissions → Add** → nazwa np. `fabo-prod` → zapisz. **Klucz jest pokazany tylko raz** — zapisz w menedżerze haseł; do fabo wpisuje go osoba konfigurująca (nie e-mailem, nie czatem).
2. Konfiguracja fabo — [WDROZENIE_FABO.md](WDROZENIE_FABO.md) (adres API, klucz, pełna synchronizacja katalogu).
3. Klucz buildu strony (osobny od klucza fabo): admin → **Klucze API buildu strony → Add** → np. `vendeck-build` → zapisz; klucz do `.env` strony jako `FABOSTORE_BUILD_KEY`. Otwiera tylko `/api/build/v1/catalog/` ([API_BUILD.md](API_BUILD.md)).
4. Po synchronizacji sprawdź katalog (kluczem buildu):
   ```bash
   curl -s -H "Authorization: Api-Key $FABOSTORE_BUILD_KEY" "https://api.vendeck.com/api/build/v1/catalog/?lang=pl" | python3 -c "import json,sys; d=json.load(sys.stdin); print(len(d['brands']), 'marek,', sum(len(b['models']) for b in d['brands']), 'modeli')"
   ```
   Liczby powinny odpowiadać opublikowanym markom i modelom w fabo (z pokładem gotowym do pokazania — [API_FABO.md §2.3](API_FABO.md)).

## 9. Wdrożenie strony vendeck.com (na Macu)

Dopiero gdy katalog z kroku 8 ma dane — strony marek i modeli powstają w buildzie z tego katalogu. Szczegóły: `~/dev/html/html-vendeck/docs/wdrozenie.md`.

```bash
cd ~/dev/html/html-vendeck
grep '^api\|^buildApi' src/data/site.yaml        # api (leady): …/api/public/v1, buildApi (katalog): …/api/build/v1
# w .env strony: FABOSTORE_BUILD_KEY (krok 8.3)
CATALOG_REQUIRED=1 npm run build                 # „Katalog: N marek, M modeli, grafiki: K …”; build bez błędów
npm run preview                                  # http://localhost:8080 — przegląd, potem Ctrl+C
DRY_RUN=1 npm run deploy                         # lista plików do wysłania
npm run deploy
```

Sprawdzenie na `https://vendeck.com`:
1. Strona główna: wyszukiwarka (statyczny indeks, bez zapytań do API) zwraca łodzie z katalogu; „nie znaleziono” prowadzi do formularza.
2. `/katalog/` → marka → model: grafiki pokładów z dopiskiem „Wizualizacja poglądowa”, przełączanie wariantów.
3. `/skanowanie/`: mapa się ładuje, „Użyj mojej lokalizacji” na telefonie pyta o zgodę, wysłanie testowego zgłoszenia → podziękowanie, mail do klienta i powiadomienie do zespołu.
4. `/en/quote/`: wersja EN bez sekcji skanowania.
5. Zgłoszenie testowe usuń w adminie fabostore (albo niech fabo je pobierze i potwierdzi — krok z [WDROZENIE_FABO.md](WDROZENIE_FABO.md)).

**Ważne:** strony katalogu na vendeck.com są statyczne. Nowe łodzie i pokłady z fabo pojawiają się na stronie (razem z wyszukiwarką) dopiero po `npm run sync` na stronie (build + deploy tylko po zmianie katalogu).

## 10. Po wdrożeniu

1. Po kilku dniach bez problemów z HTTPS: w `/etc/fabostore/fabostore.env` `SECURE_HSTS_SECONDS=31536000`, potem w `/opt/fabostore`: `docker compose -f docker-compose.prod.yml up -d` (z ustawionymi `FABOSTORE_UID/GID`, jak w kroku 6) i `curl -sI https://api.vendeck.com/healthz/ | grep -i strict` → `max-age=31536000`.
2. TTL rekordu `api` w kei.pl podnieś do zwykłej wartości (np. 3600).
3. Monitor dostępności z zewnątrz na `https://api.vendeck.com/healthz/` (UptimeRobot albo KAPITANAT) — maile z `ADMINS` nie przyjdą, gdy cały serwer leży.
4. Kopie: nocna kopia lokalna (`fabostore-kopia.timer`, 03:45, `/srv/fabostore-kopie`, 14 nocy) + codzienny backup całego VPS w OVH. Kopia poza OVH (pull na NAS) — do zrobienia. Sprawdzenie: `systemctl list-timers | grep fabostore`, `sudo ls -l /srv/fabostore-kopie`.
5. Pamięć: po tygodniu `free -m` i `docker stats --no-stream` — jeśli swap rośnie, rozważ większy VPS.

## Typowe problemy

| Objaw | Przyczyna / co zrobić |
|---|---|
| Caddy nie pobiera certyfikatu dla `api.vendeck.com` | DNS wskazuje jeszcze kei.pl (krok 3) albo port 80 zablokowany; `sudo journalctl -u caddy -f` |
| `400 Bad Request` z Django | host nie jest w `DJANGO_ALLOWED_HOSTS` (lista rozdzielana spacjami, nie przecinkami) |
| admin: błąd CSRF / „Forbidden (Origin checking failed)” | brak `https://panel-portowa5.tailefea3.ts.net:8446` w `DJANGO_CSRF_TRUSTED_ORIGINS`; po zmianie `docker compose up -d` |
| formularz nie wysyła, w konsoli błąd CORS albo `POST …/leads/` → 403 | `CORS_ALLOWED_ORIGINS` bez `https://vendeck.com`; po zmianie `up -d` |
| formularz: 429 dla wszystkich | limity liczone z ostatniego wpisu `X-Forwarded-For` (ustawia Caddy); jeśli przed VPS pojawi się inne proxy/CDN (np. Cloudflare), trzeba zmienić `get_client_ip` i `NUM_PROXIES` |
| `docker compose` w `/opt/fabostore` pyta o `FABOSTORE_UID` | ustaw `export FABOSTORE_UID=$(id -u fabostore) FABOSTORE_GID=$(id -g fabostore)` albo uruchamiaj przez `deploy.sh` |
| kontener `app` się restartuje, `Permission denied` na `/srv/www/fabostore/...` | katalogi nie należą do `fabostore` — uruchom ponownie `sudo deploy/install.sh` |
| zdjęcie leada w adminie: 404 albo pusta odpowiedź | `caddy` bez dostępu do `/srv/www/fabostore/private` (ACL z `install.sh`) albo błąd w `handle_response` w Caddyfile |
| kontenery nie widzą bazy / redisa po `fabostore-fw.sh` | zapora blokuje własną podsieć — reguła `-d 172.30.92.0/24 -j RETURN` musi być przed regułami DROP |
| build strony: `Katalog: API niedostępne` | API nie odpowiada z Maca — krok 7; `CATALOG_REQUIRED=1` celowo przerywa deploy |
| build strony: `403` z `/api/build/v1/catalog/` | brak albo zły `FABOSTORE_BUILD_KEY`, klucz unieważniony (*Revoked*) albo użyty klucz fabo |
