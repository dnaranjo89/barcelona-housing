# Barcelona Housing — Neighborhood Atlas

Static site that visualises Barcelona housing prices per *barri* on a Leaflet choropleth, with a time slider over multiple data sources (2009 → 2026), plus a buy-vs-rent calculator.

The repository also includes a private FastAPI service that imports property
details supplied by the user, compares them with the neighborhood datasets, and
produces a transparent opportunity score plus an optional Azure OpenAI analysis.

🔗 **Live site**: https://dnaranjo89.github.io/barcelona-housing/

## Pages

- **`index.html`** — Main map. Time slider over all 73 *barris*. Indicators:
  - Global buy consensus — monthly €/m² combining transacted, Idealista and Fotocasa with confidence metadata
  - Global rent estimate — monthly €/month, preserving granular Fotocasa observations and interpolating annual gaps
  - Asking — Idealista (district × time-varying barri ratio, monthly)
  - Transacted — Open Data BCN (cadastral, quarterly)
  - Fotocasa annual / monthly (asking)
  - Cadastral, transactions count, etc.
  - Conflictividad — Guardia Urbana civic-conflict incidents per barri (annual)
  - Conflictividad per cápita — same, normalized per 1,000 inhabitants (padró)
- **`calculadora.html`** — Buy vs rent calculator (Spanish). Spanish mortgage (sistema francés), invests rent savings + initial down payment at alternative return, monthly compounding. Inputs persist in `localStorage`.
- **`sagrera.html`** — La Sagrera deep-dive (Idealista monthly, Tinsa, etc.).

## Data sources

See `bcn_housing_data_sources.md` and `raw_snapshots/README.md` for full provenance.
To add a zone outside Barcelona city (e.g. Montgat), see **`ADDING_NEW_ZONES.md`**.

Key sources:
- **Open Data BCN** — quarterly transacted prices per barri (2014-2025)
- **Guardia Urbana incidents** — annual civic-conflict incidents per barri (Open Data BCN, 2016-2025)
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

## Opportunity analysis service

The service does not run a server-side portal scraper. Its dashboard generates
a personal bookmarklet that captures listing cards or visible text from an
Idealista page already open in the user's browser and sends only that data to
the analyzer. Pasted text or JSON remains available as a fallback.

```bash
python3.12 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
cp .env.example .env
# Set APP_PASSWORD and, for unstructured imports, Azure OpenAI settings.
set -a; source .env; set +a
uvicorn app.main:create_app --factory --reload
```

Open `http://127.0.0.1:8000`. The service stores local state in
`data/housing.db`. Structured JSON requires at least `title`, `price`, and
`built_area_m2`; `neighborhood` enables comparison with the Barcelona datasets.

The same authenticated service serves the existing map at `/mapa/`, including
its buy-vs-rent calculator and La Sagrera page. Use the dashboard's
**Mapa de barrios y calculadora** link. The Azure ZIP and Docker image include
the six public map assets listed in `app/map_site.py`; the repository directory
itself is never exposed as static content. Only map pages allow the existing
Leaflet/Chart.js CDN dependencies and hashed inline scripts; the analyzer keeps
its stricter content security policy. GitHub Pages continues to work unchanged.

Set `IDEALISTA_LIST_URL` in the ignored `.env` or Azure application settings to
use your private favorites invitation link. Without it, the dashboard links to
Idealista's home page. Never put invitation tokens or credentials in source code.

The score is split into price versus market, rental return, market dynamics,
property quality, and risk resilience. Model output never replaces the
deterministic price and financial calculations.

### Editable property valuation

Each imported listing has a separate **Valoración ajustada del inmueble** panel.
With Azure AI enabled, the model classifies seven factors (condition, kitchen
and bathrooms, floor/elevator, light, building/ITE, energy, and micro-location),
with evidence, source and confidence. Listing photo URLs are sent as image inputs
to the configured Azure model, not merely included as text. Do not treat visual
observations as verification of an ITE, energy certificate or hidden installations.
Without AI, factors start as explicitly unknown and neutral, and remain editable.

`app/valuation.py` is the versioned, deterministic rules catalog (`skill-v1`),
adapted from `skill_tasacion_inmobiliaria_claude.md`. Initial coefficients use
the midpoint of each documented range. The model chooses criteria, never
percentages. Kitchen/bathroom improvements use a multiplicative factor and
are not automatically added on top of a complete recent renovation.

In the listing detail, choose a criterion or enter a bounded coefficient and
an optional reason. Preview recalculates without saving; **Guardar cambios**
persists the changes. Resetting a factor restores its current AI proposal.
Manual overrides and reasons survive reanalysis, reimport and application restart
for the same listing identity. Existing fingerprint rules still apply: include
a stable source URL or external ID to match a listing after a price change.
Edits are stored in the private SQLite analysis and its snapshots, never in
the public market datasets. Older records remain readable and editable.

The valuation uses the stored analysis's transacted neighborhood €/m² and period
from Open Data BCN, not the asking-price consensus or a live Notariado PDF.
Reanalysis refreshes the market context. Missing transacted data produces no
monetary estimate, rather than substituting a different source. The estimate
describes the property's current condition, excludes purchase taxes and expenses,
and **does not alter the opportunity score or ranking**.

These are uncalibrated heuristics, not an appraisal. The compounded multiplier
is bounded to 0.65–1.40 with an explicit warning when capped. The displayed
scenario range is ±(10% + 15% × (1 − mean observation confidence)); unknown
factors contribute zero confidence. Manual overrides do not manufacture
evidence or increase confidence. This range is not a statistical confidence
interval, and the neighborhood base is not an individual comparable.

Authenticated JSON endpoints:

- `POST /api/listings/{id}/valuation/preview`: calculate without persistence.
- `PATCH /api/listings/{id}/valuation`: save only the supplied changes.

Both accept `{"changes":[{"key":"condition","override":{"coefficient":1.06,
"criterion":null,"reason":"Reviewed during visit"}}]}`. Use `"override":null`
to reset that factor; omitted factors are preserved. Unknown categories, invalid
criteria, duplicate keys, non-finite numbers and out-of-range values are rejected.

### Azure deployment

The deployment follows the Bicep + Linux App Service pattern used by
`ibkr-alerts`. It creates a dedicated GlobalStandard `gpt-4.1-mini` deployment
and grants the web app's managed identity the Cognitive Services OpenAI User
role. No model API key is stored in App Service.

```bash
infra/scripts/deploy.sh prod rg-housing-opportunities-prod westeurope
infra/scripts/deploy_app.sh rg-housing-opportunities-prod <web-app-name>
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

## Consensus indicators

The default buy layer is a robust weighted median of transacted prices and
bias-adjusted Idealista/Fotocasa asking prices. Neighborhood and monthly
observations receive more weight than district proxies and annual observations.
Every cell records its components, source disagreement, and confidence score.

The rent consensus remains in Fotocasa's published €/month unit. Monthly values
are used directly and gaps between annual observations are interpolated.
Recent annual observations may be carried forward for at most six months with
a low confidence score when a neighborhood is missing from the monthly sample.
Idealista's municipal €/m²/month series is kept separate because converting it
without dwelling-area data would introduce false precision.

## License

Data follows source licenses (Open Data BCN: CC-BY 4.0; Idealista: editorial citation).
Code: MIT.
