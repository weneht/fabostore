# Audyt gotowości do wdrożenia — 2026-12-10

Stan: commit `007d922` (API DE/CS) + poprawka ruff. Instrukcja wdrożenia: [WDROZENIE_API.md](WDROZENIE_API.md).

**Werdykt: kod gotowy do wdrożenia.** Blokery są poza kodem: VPS, DNS `api.vendeck.com`, SMTP z SPF/DKIM, certyfikat — kroki 2–5 instrukcji.

## Sprawdzone

| Obszar | Wynik |
|---|---|
| Testy (`pytest`) | 114 passed |
| CI na GitHubie | ostatni push (`007d922`) **czerwony** — ruff E501 w 2 liniach (`lang` z DE/CS); poprawione lokalnie, czeka na push |
| Migracje | `makemigrations --check` bez zmian; `0002_jezyki_de_cs` w catalog i leads |
| `check --deploy` (PROD) | 3 ostrzeżenia, wszystkie świadome: W008 (`SECURE_SSL_REDIRECT` — przekierowanie robi nginx), W005/W021 (HSTS bez subdomen i preload — inne subdomeny vendeck.com są na kei.pl) |
| Obraz `Dockerfile.prod` | buduje się; `.mo` dla pl/en/de/cs; `collectstatic` w obrazie |
| nginx | `nginx -t` OK; tylko `/api/`, `/admin/`, `/healthz/`, `/static/`, `/media/`; reszta → 301 na vendeck.com; `robots.txt` Disallow |
| Obraz w trybie PROD (lokalnie, baza dev) | `/healthz/` 200, `catalog/?lang=cs` 200 + `Content-Language: cs`, `leads/config/?lang=de` 200, API fabo bez klucza 403, admin 302 do logowania, CORS tylko dla `https://vendeck.com`, HSTS wysyłany |
| Sekrety | `.env*` poza gitem i poza obrazem (`.dockerignore`); `SECRET_KEY` bez domyślnej wartości (brak = błąd startu) |

## Do zrobienia przed / przy wdrożeniu

1. **Push poprawki ruff** — inaczej CI zostaje czerwone (instrukcja, krok 1, każe sprawdzić CI).
2. **Infrastruktura** (instrukcja, kroki 2–5): VPS, rekord `A api`, `.env.prod`, certyfikat. Na start `SECURE_HSTS_SECONDS=300` (w `.env.prod-sample` jest `31536000` — instrukcja każe zmienić).
3. **SMTP**: dostawca, SPF, DKIM, DMARC ([KONFIGURACJA_VENDECK.md](KONFIGURACJA_VENDECK.md)) — bez tego potwierdzenia dla klientów i powiadomienia trafią do spamu.
4. **Kolejność**: fabostore → synchronizacja katalogu z fabo → dopiero build i deploy strony (strona wymaga `lang=de|cs`).

## Ryzyka i braki (nie blokują startu)

- **Obieg leadów strona → fabostore → fabo** — działa: pobieranie i ack w fabo od v3.66.0 (REQ-044), katalog fabo → fabostore od REQ-047; kontrakt pól zgodny. Braki po stronie fabo ([DO_ZROBIENIA_W_FABO.md](DO_ZROBIENIA_W_FABO.md)):
  - `FABOSTORE_API_URL` w `.env.prod-sample` fabo wskazuje jeszcze `products.vendeck.com` — na PROD musi być `https://api.vendeck.com/api/v1`;
  - `language` `de`/`cs` (od dziś) fabo zapisuje jako `pl`;
  - `kind` (`scan`/`quote`) i `material` nie są zapisywane w fabo — zapytanie o wycenę wygląda w fabo jak zgłoszenie skanowania bez adresu, a wybrany materiał przepada (jest tylko w mailu z fabostore).
- **Kopie zapasowe** bazy i `/srv/www/fabostore/` — nieskonfigurowane (instrukcja, krok 10).
- **Monitor dostępności** — maile o błędach (niżej) nie przyjdą, gdy padnie cały serwer; warto dodać zewnętrzny monitor `/healthz/` (instrukcja, krok 10).
- **Pierwszy start celerybeat** może się restartować, zanim `app` skończy migracje (tabele `django_celery_beat`) — `restart: always` to załatwia, w logach mogą być błędy z pierwszych sekund.
- **Treści DE/CS katalogu** — fabo wysyła tylko PL i EN; nazwy i opisy pokładów w DE/CS będą po angielsku (fallback).

## Poprawione przy audycie

- ruff: zawinięte 2 linie `OpenApiParameter` (`public_views.py`, `public_lead_views.py`).
- **Maile o błędach**: `ADMINS` w `.env.prod` → mail przy każdym błędzie (ERROR) aplikacji, żądania 500 i zadania Celery; ten sam błąd najwyżej raz na 15 min (`common/log.py`); zapytania z obcym `Host` bez maili.
- [WDROZENIE_API.md](WDROZENIE_API.md): repo jest już na GitHubie; `deploy.sh` nie buduje CSS i nie zakłada grup uprawnień.
