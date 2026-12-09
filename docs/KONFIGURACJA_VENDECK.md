# Konfiguracja domeny vendeck.com dla fabostore

fabostore to backend (publiczne API dla vendeck.com, API dla fabo, panel admina) pod subdomeną **`api.vendeck.com`** na VPS OVH — osobno od strony vendeck.com (hosting kei.pl).
Poniżej wymagania wobec DNS i poczty. Wdrożenie krok po kroku: [WDROZENIE_API.md](WDROZENIE_API.md).

## DNS (wymagane przed pierwszym certyfikatem)

Stan sprawdzony 2026-12-09: DNS domeny prowadzi kei.pl (`ns1.kei.pl`, `ns2.kei.pl`), w strefie jest rekord wildcard `*.vendeck.com` → `94.152.10.77` (hosting kei.pl). Dlatego `api.vendeck.com` już się rozwiązuje — ale na serwer strony, nie na VPS.

- [ ] Rekord `A`: `api.vendeck.com` → IPv4 VPS OVH (`<IP_VPS>`). Rekord dla konkretnej nazwy ma pierwszeństwo przed wildcardem.
- [ ] Rekord `AAAA`: `api.vendeck.com` → IPv6 VPS — tylko jeśli VPS ma skonfigurowane IPv6; w przeciwnym razie **nie dodawać** (Let's Encrypt i przeglądarki próbowałyby IPv6).
- [ ] `CAA`: obecnie brak (każdy urząd może wystawić certyfikat). Jeśli kiedyś zostanie dodany, musi zezwalać na Let's Encrypt: `vendeck.com. CAA 0 issue "letsencrypt.org"`.
- [ ] Brak rekordu `CNAME` dla `api` (CNAME nie może współistnieć z `A`).

Certyfikat HTTPS dla `api.vendeck.com` wystawia i odnawia VPS (certbot w `docker-compose.prod.yml`) — po stronie kei.pl nic więcej nie trzeba.

`products.vendeck.com` nie działał produkcyjnie (rozwiązuje się tylko przez wildcard na kei.pl), więc nie wymaga przekierowań ani rekordów.

## E-mail (do ustalenia)

fabostore wysyła maile: potwierdzenie zgłoszenia klientowi, powiadomienie o nowym leadzie, alert o przekroczeniu globalnego limitu leadów.

- [x] Adres nadawcy: `VENDECK <no-reply@vendeck.com>` (domyślnie w `settings.py`); odpowiedzi klientów → `LEAD_REPLY_TO` (domyślnie `vendeck@aquavendo.com`).
- [ ] Ustalić dostawcę SMTP.
- [ ] W DNS domeny nadawcy: wpis **SPF** obejmujący dostawcę SMTP (dopisać do istniejącego rekordu SPF, nie tworzyć drugiego).
- [ ] **DKIM**: rekord(y) od dostawcy SMTP.
- [ ] **DMARC**: jeśli domena go nie ma — przynajmniej `v=DMARC1; p=none; rua=mailto:…`.

Bez SPF/DKIM maile będą trafiać do spamu albo zostaną odrzucone.

## Uwagi

- HSTS ustawiany przez fabostore dotyczy tylko `api.vendeck.com` (bez `includeSubDomains`) — nie wpływa na vendeck.com ani inne subdomeny.
- Przeglądarka woła API z `https://vendeck.com` — ta domena (i `www`) musi być w `CORS_ALLOWED_ORIGINS` w `.env.prod`.
- `api.vendeck.com` nie ma stron: nginx przepuszcza do aplikacji tylko `/api/`, `/admin/`, zdjęcia leadów w adminie i `/healthz/`; reszta → 301 na `https://vendeck.com/`, `robots.txt` blokuje indeksowanie.
