# Cached raw HTML snapshots

All HTML in this directory is the **authoritative offline copy** of every
upstream page used to build `datasets.json`. Future agents and rebuilds
should read from here first and never re-scrape unless a refresh is
explicitly requested. Live re-fetching is fragile because:

- `idealista.com` returns HTTP 403 + a DataDome captcha to most automated
  clients (curl, requests, headless Playwright).
- `web.archive.org` rate-limits and occasionally serves stale or
  partial captures.
- `fotocasa.es` requires User-Agent spoofing and only returns the inline
  base64 JSON variables we depend on if the page renders without JS errors.

## Layout

```
raw_snapshots/
├── idealista_v2/                    # 10 districts, /historico/ pages
│   ├── ciutat-vella.html            #   Long monthly time series of asking €/m².
│   ├── eixample.html                #   Source for `asking` indicator (the
│   ├── ...                          #   district series; barris derive via ratio).
│   └── sant-marti.html
│
├── idealista_barri_tables/          # 10 districts, press-room main page
│   ├── ciutat-vella.html            #   Contains the per-barri table:
│   ├── eixample.html                #   barri name | precio €/m² | var % | máx.
│   ├── ...                          #   Source for the barri/district ratios in
│   └── sant-marti.html              #   raw_data/idealista_barri_table.json.
│
├── idealista_barri_live/            # Reserved for future Playwright dumps
│   └── (empty — DataDome blocks headless)
│
├── idealista_municipis/             # Whole municipalities outside BCN city
│   ├── montgat.html                 #   Monthly asking €/m² from the /historico/
│   │                                #   report (Montgat, Maresme). Same
│   │                                #   data-sortable format as idealista_v2/;
│   │                                #   parsed by build_data.parse_idealista_municipi.
│   └── montgat_rent.html            #   Monthly asking RENT €/m²·mes (sparse,
│                                    #   ends 2022-06). Feeds the `asking_rent`
│                                    #   indicator. See ADDING_NEW_ZONES.md.
│
├── fotocasa/                        # 73 barris from indice-precio-vivienda
│   └── <barri-slug>.html            #   One file per barri. Inline JS exposes
│                                    #   ysd/msd/yrd/mrd base64 vars decoded by
│                                    #   scrape_fotocasa.py.
│
├── tinsa/                           # IMIE quarterly (legacy, currently unused)
│
└── idealista_*.html                 # Older single-district scratch files
                                     # superseded by idealista_v2/.
```

## Provenance per directory

| Directory                       | Captured                | Source                                                                                                | Used by                              |
| ------------------------------- | ----------------------- | ----------------------------------------------------------------------------------------------------- | ------------------------------------ |
| `idealista_v2/`                 | 2026-05-06 (live)       | `idealista.com/sala-de-prensa/informes-precio-vivienda/venta/.../<distrito>/historico/` via Playwright MCP | `build_data.parse_idealista_district` |
| `idealista_v2_2026_05/`         | 2026-05-06 (live)       | Dated copy of `idealista_v2/` from the live Playwright scrape                                         | (archive of fresh scrape)            |
| `idealista_live_2026_05/`       | 2026-05-06 (live)       | `idealista.com/sala-de-prensa/informes-precio-vivienda/venta/.../<distrito>/` (press-room main pages) via Playwright MCP. Contains `<slug>.html` per district + `all_districts.json` (already-parsed tables). | `parse_idealista_live_2026_05.py` → `raw_data/idealista_barri_table.json` |
| `idealista_barri_tables/`       | 2025-10-13 (Wayback)    | Older Wayback dump, kept as fallback if a future live scrape fails                                    | `scrape_idealista_barri_tables.py`   |
| `fotocasa/`                     | 2025-Q4                 | `fotocasa.es/indice-precio-vivienda/barcelona-capital/<slug>` (live, UA-spoofed)                                  | `scrape_fotocasa.py`                 |
| `tinsa/`                        | 2024                    | tinsa IMIE PDF/HTML extracts                                                                          | (currently unused)                   |

## Derived JSON outputs (kept under `raw_data/`)

- `raw_data/idealista_barri_table.json` — parsed `idealista_barri_tables/`
  (50/73 barris matched directly; rest mapped via grouped labels).
- `raw_data/fotocasa_barri_history.json` — parsed `fotocasa/` (66 barri-level
  + 7 district-proxy).
- `raw_data/idealista_user_screenshot_2026_04.json` — manual override for 2
  Sant Martí barris (Poblenou, Diagonal Mar) that the Wayback snapshot lacks.
  Captured from a screenshot the user shared on 2026-05-06.

## Refreshing

Don't refresh on every build. The data is monthly/quarterly at best.

If a refresh is explicitly requested:

- **Idealista press tables / historico**: re-run `scrape_idealista_barri_tables.py`
  (uses Wayback). Live `scrape_idealista_live.py` will fail with DataDome 403
  unless run with a real browser session — leave the existing snapshots in
  place if scraping fails.
- **Fotocasa**: re-run `scrape_fotocasa.py`. Will overwrite `fotocasa/*.html`
  and regenerate `fotocasa_barri_history.json`.
- **User screenshot overrides**: edit
  `raw_data/idealista_user_screenshot_2026_04.json` (or add a new dated file
  and update the loader path in `build_data.load_recent_idealista_ratios`).

After any refresh, regenerate `datasets.json` with:

```
python3 build_data.py
```
