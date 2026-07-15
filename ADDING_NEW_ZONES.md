# Adding a new zone (municipality outside Barcelona city)

Runbook for pulling historical prices for a zone that is **not** one of the 73
Barcelona *barris* (e.g. Montgat, or any Maresme/Vallès/Baix Llobregat town) and
making it show up on the `index.html` map.

Worked example below: **Montgat** (Maresme). It shipped as map code `MG`.

---

## 0. Data model recap

- The map (`index.html`) is a Leaflet choropleth that joins **`barris.geojson`**
  to **`datasets.json`** on `feature.properties.BARRI` (the region code).
- Each indicator in `datasets.json` is `{period: {BARRI_code: {name, price, district, ...}}}`.
- `map.fitBounds(geojsonLayer.getBounds())` auto-frames every feature, so adding
  a far-away polygon simply zooms the map out to include it — no code change needed.

A whole municipality is modelled as **one extra feature** with a non-numeric
code (e.g. `MG`) and injected into the **`asking`** indicator as its *actual*
municipal €/m² (`level: "municipality"`, `ratio: 1.0`, no barri calibration).

---

## 1. Scrape the historical asking series (idealista press room)

Idealista publishes a monthly municipal series in the same format as the BCN
district pages. **Do not use curl/requests/plain fetch** — idealista returns
`403 + DataDome` captcha. Use the **Playwright MCP** browser, which passes the
"Verificación del dispositivo" automatically after a few seconds:

1. `playwright-browser_navigate` to the listing or report page.
2. `playwright-browser_wait_for` ~5 s (the captcha iframe self-resolves; the
   page title changes from `idealista.com` to the real title).
3. Navigate to the **historic** report:

   ```
   https://www.idealista.com/sala-de-prensa/informes-precio-vivienda/venta/
     cataluna/barcelona-provincia/<municipio-slug>/historico/
   ```

   (note the `/venta/` segment — without it the URL 404s; there is a parallel
   `/alquiler/.../historico/` for rents.)

4. Extract the monthly series with `playwright-browser_evaluate`. Each row is
   `<td data-sortable="YYYY-MM-01">Mes AAAA</td><td data-sortable="3702.84">3.703 €/m2</td>`.
   Rows with `n.d.` have `data-sortable="-"` — skip them.

## 2. Save the raw snapshot

Store the table under **`raw_snapshots/idealista_municipis/<slug>.html`** in the
exact idealista `data-sortable` format (header comment with source URL + capture
date). This mirrors `raw_snapshots/idealista_v2/*.html` so the build reuses the
same regex and never has to re-scrape (see `raw_snapshots/README.md`).

## 3. Get the boundary polygon

Fetch the municipal admin boundary from OSM Nominatim (returns `[lon,lat]`
Polygon, same as `barris.geojson`):

```bash
curl -s -A "buydata-housing-map/1.0 (research)" \
  "https://nominatim.openstreetmap.org/search?q=<Municipio>%2C%20Barcelona%2C%20Spain&format=json&polygon_geojson=1&limit=3"
```

Pick the `relation` / `administrative boundary` result. ~150–200 points is fine
(comparable to a barri); no simplification needed.

## 4. Add the feature to `barris.geojson`

Append one feature with a **unique non-numeric `BARRI` code** and the properties
the UI reads (`BARRI`, `NOM`, `DISTRICTE`):

```python
{
  "type": "Feature",
  "properties": {"BARRI": "MG", "NOM": "Montgat", "DISTRICTE": "Maresme",
                 "TERME": "Montgat", "IS_MUNICIPALITY": True,
                 "SOURCE": "OpenStreetMap relation (administrative boundary), via Nominatim"},
  "geometry": <osm geojson>
}
```

`two_digit("MG")` returns `"MG"` unchanged, and the district backbone loop skips
it (its `DISTRICTE` has no Idealista district series), so it never interferes
with the 73 barris.

## 5. Wire it into `build_data.py`

Already generalised — just extend the maps at the top of the municipality block:

```python
MUNICIPI_SLUG = {"MG": "montgat"}                       # map code → snapshot slug
MUNICIPI_META = {"MG": {"name": "Montgat", "district": "Maresme"}}
```

`parse_idealista_municipi()` parses the snapshot and `build_municipis()` builds
the cells; `main()` injects them into the `asking` indicator, **clipped to the
Barcelona period range** so the time-slider domain stays aligned (the newest
municipal months beyond the BCN backbone are intentionally dropped; the full
series is preserved in the snapshot).

The UI shows these cells with the label **"🏙️ Precio municipal (Idealista,
fuera de BCN ciudad)"** via the `level === 'municipality'` branch in
`updateInfoPanel()`.

## 6. Rebuild & verify

```bash
python3 build_data.py           # regenerates datasets.json (needs Open Data BCN API reachable)
python3 -m http.server 8765     # open http://localhost:8765/index.html
```

> ⚠ `build_data.py` fetches the cadastral/notarial indicators live from the
> Open Data BCN CKAN API. If that API is down (500/timeout), a full rebuild
> fails on an **unrelated** indicator. In that case, inject the municipality
> straight into the existing `datasets.json` by importing the helpers:
>
> ```python
> import json, build_data as bd
> ds = json.load(open('datasets.json'))
> periods = set(ds['indicators']['asking']['periods'])
> for code, per in bd.build_municipis(allowed_periods=periods).items():
>     for p, cell in per.items():
>         ds['indicators']['asking']['data'].setdefault(p, {})[code] = cell
> json.dump(ds, open('datasets.json','w'), ensure_ascii=False)
> ```

Confirm on the map: the new polygon is drawn, colored for periods with data, and
the info panel shows the municipal label.

---

## Rent / yield

The `/alquiler/.../historico/` page gives monthly asking **rent** €/m²·month.
It is wired in as a standalone indicator **`asking_rent`** (unit `€/m²·mes`):

- Save the snapshot as `raw_snapshots/idealista_municipis/<slug>_rent.html`
  (same `data-sortable` format).
- `build_municipis_rent()` parses `<slug>_rent` and `main()` builds the
  `asking_rent` indicator via `municipis_to_periods()`.
- Only municipalities appear on the map for this indicator (Barcelona barris are
  not covered). `index.html` formats the `€/m²·mes` unit with one decimal.

> ⚠ The municipal rent sample on idealista is small: for Montgat the series is
> sparse and its last reliable point is **2022-06** (~12.1 €/m²·mes). For a
> current rent/yield figure, cross-check a portal like Fotocasa or
> Engel & Völkers (≈13.8 €/m²·mes for flats in 2025-2026).
