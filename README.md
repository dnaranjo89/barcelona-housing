# Barcelona Housing — Neighborhood Atlas

Static site that visualises Barcelona housing prices per *barri* on a Leaflet choropleth, with a time slider over multiple data sources (2009 → 2026), plus a buy-vs-rent calculator.

🔗 **Live site**: https://dnaranjo89.github.io/barcelona-housing/

## Pages

- **`index.html`** — Main map. Time slider over all 73 *barris*. Indicators:
  - Asking — Idealista (district × time-varying barri ratio, monthly)
  - Transacted — Open Data BCN (cadastral, quarterly)
  - Fotocasa annual / monthly (asking)
  - Cadastral, transactions count, etc.
- **`calculadora.html`** — Buy vs rent calculator (Spanish). Spanish mortgage (sistema francés), invests rent savings + initial down payment at alternative return, monthly compounding. Inputs persist in `localStorage`.
- **`sagrera.html`** — La Sagrera deep-dive (Idealista monthly, Tinsa, etc.).

## Data sources

See `bcn_housing_data_sources.md` and `raw_snapshots/README.md` for full provenance.
To add a zone outside Barcelona city (e.g. Montgat), see **`ADDING_NEW_ZONES.md`**.

Key sources:
- **Open Data BCN** — quarterly transacted prices per barri (2014-2025)
- **Idealista press room** — district monthly /historico/ tables (2008-2026), scraped live and from Wayback Machine
- **Fotocasa** — barri-level asking/rent
- Cadastral data — INE
- Tinsa indices

Wayback per-district HTML snapshots are cached in `raw_snapshots/idealista_wayback_history/` so anyone can rebuild without re-scraping.

## Build

```bash
python3 build_data.py     # rebuilds datasets.json
python3 build_sagrera.py  # rebuilds sagrera_history.json
```

Then open `index.html` in a browser, or serve locally:

```bash
python3 -m http.server 8765
```

## Time-varying barri calibration

The Idealista `asking` indicator combines **district-level monthly backbone** (high quality, 215 months) with **time-varying barri/district ratios** linearly interpolated between anchor points:

- Open Data BCN annual actuals (2009-2015) per barri
- Idealista Wayback per-district press tables (~14 snapshots 2022-2025)
- Idealista live press tables (2026-04, full 73 barris)

Each rendered cell carries `ratio_source` so you can audit the chain. 67/73 barris have ≥1 anchor; the remaining 6 fall back to district price (ratio=1).

## License

Data follows source licenses (Open Data BCN: CC-BY 4.0; Idealista: editorial citation).
Code: MIT.
