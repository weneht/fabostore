# Styl wizualny fabostore (products.vendeck.com)

> **Archiwum (2026-12-09):** fabostore nie ma już stron ani szablonów w stylu vendeck.com — opis nieaktualny.

fabostore ma wyglądać jak **część vendeck.com**. Wygląd nie jest projektowany tutaj — przychodzi ze strony
(kod strony: `~/dev/html/html-vendeck`; tokeny marki: `~/work/vendeck/01_identyfikacja/tokens/`) przez eksport:

```bash
cd ~/dev/html/html-vendeck && npm run build && npm run export:fabostore
cd ~/dev/django/fabostore && npm run build      # przebudowa CSS
```

## Pliki generowane — nie edytuj ich tutaj

| Plik (`app/theme/…`) | Co to |
|---|---|
| `templates/vendeck/head_{pl,en}.html` | theme-color, favicon, preload fontów |
| `templates/vendeck/header_{pl,en}.html` | nagłówek vendeck.com (wersja przyklejona, zawsze widoczna) z pełnym menu |
| `templates/vendeck/mobile_menu_{pl,en}.html` | menu mobilne vendeck.com |
| `templates/vendeck/footer_{pl,en}.html` | stopka vendeck.com |
| `static_src/vendeck/theme.css` | tokeny marki → `@theme` Tailwinda (kolory, font, role typograficzne) |
| `static_src/vendeck/shared.css` | style wspólne: `.btn-dark`, `.btn-outline`, `.btn-light`, `.btn-brand`, `.eyebrow`, `.lead-text`, `.subhead`, `.headline`, `.content`, `.glass` |
| `static/js/vendeck-nav.js`, `static/js/alpine-focus.min.js` | komponent rozwijanego menu i wtyczka Alpine focus (menu mobilne) |
| `static/fonts/inter-tight-*.woff2`, `static/img/` (favicon, ikony PWA) | font i ikony marki |
| `vendeck_brand.py` | kolory manifestu PWA |

Linki menu vendeck.com są absolutne (`https://vendeck.com/…`), linki „Katalog pokładów” i „Skanowanie łodzi” — wewnętrzne.
W wygenerowane szablony wstawiane są partiale fabostore: `_partials/language_switch.html` (parametr `cls`),
`_partials/user_menu.html` (konto / logowanie), `_partials/footer_links.html` (polityka prywatności).

## Tokeny (nazwy klas)

Kolory wyłącznie z tokenów: `navy`, `navy-deep`, `brand` (sky), `teak`, `white`, `paper` (tło strony), `muted`, `subtle`,
`line`, `line-strong`, `error`/`error-bg`, `success`/`success-bg`, `warning`/`warning-bg`. Domyślna paleta Tailwinda jest wyłączona.
Font: Inter Tight (`font-sans`). Role: `text-title`, `text-lead`, `text-headline`, `text-nav`. Żadnych wartości HEX w szablonach.

Kontrast: `brand` (sky) jako tekst tylko na ciemnym tle; na jasnym — `muted` (decyzja marki 2026-12-04).

## Komponenty tylko fabostore (`app/theme/static_src/styles.css`)
- `.container-page`, `.section`; nagłówki h1–h3 (h1 = `text-title`).
- `.btn-ghost`; stan `disabled` przycisków.
- `.card`, `.card-media` (zaokrąglenie `rounded-md`, uniesienie na hover jak na vendeck.com).
- Pola formularzy (`rounded-sm`, obramowanie `line-strong`, fokus `navy`), `.field-label`, `.field-help`, `.field-error`.
- `.step-card`, `.step-num` (+ `.is-done`), `.choice-tile`, `.choice-dot` — formularz leada: karty kroków z numerem (po wypełnieniu ✓) i kafelki wyboru (radio).
- `.user-menu-item`, `.bottom-nav-link` (dolna nawigacja na telefonie — tylko w fabostore), `.privacy`, `.swatch`.
