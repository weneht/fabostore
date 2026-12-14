# Konfiguracja fabo dla api.vendeck.com

Instrukcja krok po kroku dla osoby wdrażającej fabo: podłączenie fabo do produkcyjnego fabostore pod **`https://api.vendeck.com`**.
Kontrakt API (endpointy, pola, błędy): [API_FABO.md](API_FABO.md). Zmiany w kodzie fabo: [DO_ZROBIENIA_W_FABO.md](DO_ZROBIENIA_W_FABO.md).

Warunek wstępny: fabostore wdrożony i sprawdzony — [WDROZENIE_API.md](WDROZENIE_API.md) kroki 1–7.

Co się zmienia względem wcześniejszych ustaleń: host `products.vendeck.com` → `api.vendeck.com` (decyzja 2026-12-09). Ścieżki `/api/v1/…`, nagłówek `Authorization: Api-Key …` i format danych — **bez zmian**. fabostore nie ma już stron publicznych: katalog widzą klienci na vendeck.com, formularze leadów też są na vendeck.com (dane trafiają do fabostore jak dotąd).

---

## 1. Klucz API

1. Admin fabostore loguje się na `https://api.vendeck.com/admin/` → **API Key permissions → Add** → nazwa `fabo-prod` → zapis.
2. Klucz pojawia się **tylko raz** (fabostore trzyma jego hash). Przekazać go bezpiecznym kanałem (menedżer haseł), nie e-mailem ani czatem.
3. Zgubiony klucz → nowy klucz w adminie, stary oznaczyć jako *revoked*.

## 2. Dostęp sieciowy z serwera fabo

fabo łączy się zawsze w stronę fabostore (wychodzący HTTPS); w fabostore nie otwiera się nic w stronę LAN fabo.

1. Zapora/proxy fabo: zezwolić na wyjście do `api.vendeck.com`, TCP 443 (IP: `<IP_VPS>` — jeśli reguły są po IP; po zmianie VPS trzeba je zaktualizować).
2. Test z serwera fabo (z tego samego hosta/kontenera, z którego działa worker Celery fabo):
   ```bash
   export FS=https://api.vendeck.com/api/v1
   export KEY='<klucz>'
   curl -s -o /dev/null -w '%{http_code}\n' "$FS/leads/"                                   # 403 — bez klucza
   curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Api-Key $KEY" "$FS/leads/"  # 200
   ```
   `000` / timeout → zapora albo DNS (sprawdź `dig +short api.vendeck.com` — ma zwrócić `<IP_VPS>`, nie `94.152.10.77`).
   Błąd certyfikatu → nieaktualne certyfikaty CA w systemie fabo (`ca-certificates`).

## 3. Konfiguracja fabo

W pliku środowiska produkcyjnego fabo (`.env.*` — ten, z którego czyta aplikacja i workery Celery):

```bash
FABOSTORE_API_URL=https://api.vendeck.com/api/v1
FABOSTORE_API_KEY=<klucz>
FABOSTORE_SYNC_ENABLED=1
```

- Bez ukośnika na końcu `FABOSTORE_API_URL` — jeśli fabo skleja adresy inaczej, trzymać się tego, co już działało w DEV (`http://localhost:8200/api/v1`).
- W plikach `*-sample` fabo zmienić przykładowy host z `products.vendeck.com` na `api.vendeck.com`.
- Restart fabo tak, jak przy każdej zmianie zmiennych środowiska — **aplikacja i workery Celery** (to workery wysyłają PUT i pobierają leady).

## 4. Pełna synchronizacja katalogu

Produkcyjna baza fabostore jest pusta — trzeba wysłać cały katalog.

1. Uruchomić pełną synchronizację (`fabostore_full_sync` — [API_FABO.md §2.9](API_FABO.md)): marki, modele i pokłady paczkami przez `POST /catalog/bulk/`, potem wszystkie grafiki przez `PUT /decks/{id}/images/{id}/`.
2. Obserwować logi fabo: oczekiwane odpowiedzi `200`/`201`. `409` przy grafice = najpierw PUT pokładu (wariant musi istnieć); `400` = błąd danych do poprawy w fabo (nie ponawiać); `429`/`5xx` = ponowić z backoffem.
3. Sprawdzenie po stronie fabostore (API buildu, kluczem buildu — nie kluczem fabo; [API_BUILD.md](API_BUILD.md)):
   ```bash
   curl -s -H "Authorization: Api-Key $FABOSTORE_BUILD_KEY" "https://api.vendeck.com/api/build/v1/catalog/?lang=pl" | python3 -c "import json,sys; d=json.load(sys.stdin); print(len(d['brands']), 'marek,', sum(len(b['models']) for b in d['brands']), 'modeli')"
   ```
   Katalog w API buildu pokazuje tylko opublikowane marki i modele z co najmniej jednym pokładem gotowym do pokazania ([API_FABO.md §2.3](API_FABO.md)) — liczby mogą być mniejsze niż w fabo; to nie błąd.
4. Dać znać osobie wdrażającej stronę — dopiero teraz budujemy vendeck.com ([WDROZENIE_API.md](WDROZENIE_API.md) krok 9).

Dalej synchronizacja działa na bieżąco (PUT po zapisie w fabo, DELETE przy wycofaniu).
Uwaga: zmiany katalogu trafiają na strony modeli vendeck.com dopiero po przebudowie strony — wyszukiwarka widzi je od razu.

## 5. Leady

1. Wysłać testowe zgłoszenie z `https://vendeck.com/skanowanie/` (dane testowe, np. „Test fabo”).
2. W fabo pobrać leady (`GET /leads/?status=new`), zdjęcia (`GET /leads/{public_id}/photos/{id}/`) i potwierdzić (`POST /leads/{public_id}/ack/` z listą `photo_ids`) — [API_FABO.md §3](API_FABO.md).
3. Sprawdzić, że lead jest w fabo ze zdjęciami i lokalizacją, a w adminie fabostore zniknął (po ack fabostore usuwa dane).
4. Usunąć testowy lead w fabo.

## 6. Linki do katalogu w fabo

Jeśli fabo pokazuje gdzieś link „zobacz w katalogu” albo zapisuje adresy stron fabostore:
- strony katalogu są teraz na vendeck.com: `https://vendeck.com/katalog/<slug-marki>/<slug-modelu>/` (EN: `https://vendeck.com/en/catalogue/<slug-marki>/<slug-modelu>/`),
- slugi tworzy fabostore z nazw (zmiana nazwy w fabo = zmiana adresu); katalog z slugami (`GET /api/build/v1/catalog/`) jest od 2026-12-14 tylko dla buildu strony (klucz buildu), a fabo go nie dostaje — jeśli fabo ma linkować do strony katalogu, trzeba to ustalić osobno (np. endpoint w API fabo albo ta sama zasada tworzenia slugów po stronie fabo),
- stare adresy `https://products.vendeck.com/…` nigdy nie działały produkcyjnie — usunąć je, bez przekierowań.

## Lista kontrolna

- [ ] Klucz API `fabo-prod` założony i zapisany w menedżerze haseł
- [ ] Wyjście HTTPS z fabo do `api.vendeck.com:443` (test: 403 bez klucza, 200 z kluczem)
- [ ] `FABOSTORE_API_URL`, `FABOSTORE_API_KEY`, `FABOSTORE_SYNC_ENABLED=1` w produkcyjnym `.env` fabo; aplikacja i Celery zrestartowane
- [ ] Pliki `*-sample` fabo z hostem `api.vendeck.com`
- [ ] Pełna synchronizacja katalogu bez błędów; liczby w publicznym katalogu sprawdzone
- [ ] Testowy lead: pobrany, zdjęcia pobrane, ack, zniknął z fabostore
- [ ] Linki do katalogu w fabo (jeśli są) wskazują na vendeck.com
