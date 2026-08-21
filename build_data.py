#!/usr/bin/env python3
"""Build datasets.json by aggregating Barcelona neighborhood housing data
from multiple Open Data BCN datasets + existing transacted-price data.

All sources are listed in `sources` of the output JSON for transparency.
"""
import csv
import io
import json
import os
import re
import sys
import urllib.request
from collections import defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
RAW_DIR = os.path.join(ROOT, "raw_data")
os.makedirs(RAW_DIR, exist_ok=True)

API = "https://opendata-ajuntament.barcelona.cat/data/api/3/action/package_show?id={}"


def http_get(url, cache_name=None):
    if cache_name:
        path = os.path.join(RAW_DIR, cache_name)
        if os.path.exists(path) and os.path.getsize(path) > 200:
            return open(path, "rb").read()
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    if cache_name:
        with open(os.path.join(RAW_DIR, cache_name), "wb") as f:
            f.write(data)
    return data


def fetch_resources(dataset_id):
    meta = json.loads(http_get(API.format(dataset_id)).decode())
    return meta["result"]["resources"]


def parse_csv(raw):
    text = raw.decode("utf-8-sig", errors="replace")
    return list(csv.reader(io.StringIO(text)))


def two_digit(code):
    try:
        return f"{int(code):02d}"
    except Exception:
        return str(code).zfill(2)


# ------------------------------------------------------------------
# 1) Idealista asking prices via Open Data BCN: habitatges-2na-ma
#    Annual €/m² per neighborhood, 2009-2018 (extra years if available)
# ------------------------------------------------------------------
def build_asking():
    resources = fetch_resources("habitatges-2na-ma")
    by_year = {}
    for r in resources:
        m = re.search(r"(20\d{2})", r.get("name", ""))
        if not m:
            continue
        year = int(m.group(1))
        url = r["url"]
        try:
            raw = http_get(url, cache_name=f"asking_{year}.csv")
        except Exception as e:
            print(f"  asking {year}: SKIP ({e})", file=sys.stderr)
            continue
        rows = parse_csv(raw)
        if not rows:
            continue
        # Header: Dte., Barris, <year>
        header = rows[0]
        if len(header) < 3:
            continue
        out = {}
        for row in rows[1:]:
            if len(row) < 3:
                continue
            dte, barris, val = row[0].strip(), row[1].strip(), row[2].strip()
            if not val or val.upper() in ("ND", "N/D", "-", ""):
                continue
            # Parse "1. el Raval" -> code 1, name 'el Raval'
            m2 = re.match(r"\s*(\d+)\s*[.\-]\s*(.+)", barris)
            if not m2:
                continue
            barri_code = two_digit(m2.group(1))
            name = m2.group(2).strip()
            # Values use European format with thousand-separator '.': '2.775' = 2775
            v = val.replace(".", "").replace(",", ".")
            try:
                price = float(v)
            except ValueError:
                continue
            out[barri_code] = {"name": name, "price": round(price, 1), "source": "actual"}
        if out:
            by_year[str(year)] = out
            print(f"  asking {year}: {len(out)} neighborhoods", file=sys.stderr)
    return by_year


# ------------------------------------------------------------------
# 2) Cadastral unit value (€/m²) — est-cadastre-habitatges-valor-cadastral
#    Annual, neighborhood-level (averaged from census-section rows)
# ------------------------------------------------------------------
def build_cadastral():
    resources = fetch_resources("est-cadastre-habitatges-valor-cadastral")
    by_year = {}
    for r in resources:
        m = re.search(r"(20\d{2})", r.get("name", ""))
        if not m:
            continue
        year = int(m.group(1))
        try:
            raw = http_get(r["url"], cache_name=f"cad_{year}.csv")
        except Exception as e:
            print(f"  cadastral {year}: SKIP ({e})", file=sys.stderr)
            continue
        rows = parse_csv(raw)
        if not rows:
            continue
        header = [h.strip() for h in rows[0]]
        try:
            i_barri = header.index("Codi_barri")
            i_nbarri = header.index("Nom_barri")
            i_desc = header.index("Desc_valors")
            i_val = header.index("Valors")
        except ValueError:
            continue
        agg = defaultdict(lambda: {"name": "", "vals": []})
        for row in rows[1:]:
            if len(row) <= max(i_barri, i_nbarri, i_desc, i_val):
                continue
            if "unitari" not in row[i_desc] or "cadastral" not in row[i_desc].lower():
                continue
            try:
                v = float(row[i_val].replace(",", "."))
            except ValueError:
                continue
            code = two_digit(row[i_barri])
            agg[code]["name"] = row[i_nbarri].strip()
            agg[code]["vals"].append(v)
        out = {}
        for code, d in agg.items():
            if not d["vals"]:
                continue
            avg = sum(d["vals"]) / len(d["vals"])
            out[code] = {"name": d["name"], "price": round(avg, 1), "source": "actual"}
        if out:
            by_year[str(year)] = out
            print(f"  cadastral {year}: {len(out)} neighborhoods", file=sys.stderr)
    return by_year


# ------------------------------------------------------------------
# 2b) Neighborhood-conflict incidents managed by Guardia Urbana
#     Annual count of *quality-of-life / civic-conflict* incident types per
#     barri, from incidents-gestionats-gub. We deliberately exclude traffic,
#     parking, weather and pure-administrative categories and keep only the
#     ones a resident would perceive as neighborhood conflict / nuisance.
# ------------------------------------------------------------------
def _norm_incident(s):
    return re.sub(r"\s+", " ", s.strip().upper())


# Exact incident descriptions (Catalan) kept as "conflict" signal, normalized.
CONFLICT_INCIDENTS = {
    _norm_incident(x)
    for x in [
        "CONVIVÈNCIA VEINAL",
        "ACTIVITATS MOLESTES EN ESPAIS PÚBLICS",
        "BARALLES",
        "INCIDÈNCIES DE LOCALS",
        "INFRACCIONS EN LOCALS",
        "INSPECCIONS / CONTROLS EN LOCALS",
        "VENDA AMBULANT",
        "OCUPACIONS D'ESPAIS PÚBLICS",
        "ESPECTACLES EN ESPAIS PÚBLICS",
        "MOLESTIES PER GENERADORS",
        "ATEMPTATS",
    ]
}


def build_incidents():
    resources = fetch_resources("incidents-gestionats-gub")
    by_year = {}
    for r in resources:
        m = re.search(r"(20\d{2})", r.get("name", ""))
        if not m:
            continue
        year = int(m.group(1))
        try:
            raw = http_get(r["url"], cache_name=f"gub_{year}.csv")
        except Exception as e:
            print(f"  incidents {year}: SKIP ({e})", file=sys.stderr)
            continue
        rows = parse_csv(raw)
        if not rows:
            continue
        header = [h.strip().strip('"') for h in rows[0]]
        try:
            i_desc = header.index("Descripcio_Incident")
            i_barri = header.index("Codi_barri")
            i_nbarri = header.index("Nom_barri")
            i_n = header.index("Numero_incidents_GUB")
        except ValueError:
            continue
        agg = defaultdict(lambda: {"name": "", "n": 0})
        for row in rows[1:]:
            if len(row) <= max(i_desc, i_barri, i_nbarri, i_n):
                continue
            if not row[i_barri].strip():
                continue
            if _norm_incident(row[i_desc]) not in CONFLICT_INCIDENTS:
                continue
            try:
                n = int(row[i_n])
            except ValueError:
                continue
            code = two_digit(row[i_barri])
            agg[code]["name"] = row[i_nbarri].strip().strip('"')
            agg[code]["n"] += n
        out = {
            code: {"name": d["name"], "price": d["n"], "source": "actual"}
            for code, d in agg.items()
            if d["n"] > 0
        }
        if out:
            by_year[str(year)] = out
            print(f"  incidents {year}: {len(out)} neighborhoods", file=sys.stderr)
    return by_year


# ------------------------------------------------------------------
# 2c) Population per barri (padró), used to normalize conflict incidents
#     into a per-capita rate. Aggregates census-section rows to barri.
# ------------------------------------------------------------------
def build_population(years):
    """Return {year(str): {barri_code: population_int}} for the given years."""
    resources = fetch_resources("pad_mdbas_sexe")
    want = {str(y) for y in years}
    by_year = {}
    for r in resources:
        if r.get("format", "").upper() != "CSV":
            continue
        m = re.match(r"(20\d{2})", r.get("name", ""))
        if not m or m.group(1) not in want:
            continue
        year = m.group(1)
        try:
            rows = parse_csv(http_get(r["url"], cache_name=f"pop_{year}.csv"))
        except Exception as e:
            print(f"  population {year}: SKIP ({e})", file=sys.stderr)
            continue
        if not rows:
            continue
        header = [h.strip().strip('"') for h in rows[0]]
        try:
            i_barri = header.index("Codi_Barri")
            i_val = header.index("Valor")
        except ValueError:
            continue
        agg = defaultdict(int)
        for row in rows[1:]:
            if len(row) <= max(i_barri, i_val):
                continue
            if not row[i_barri].strip():
                continue
            try:
                agg[two_digit(row[i_barri])] += int(row[i_val])
            except ValueError:
                continue
        if agg:
            by_year[year] = dict(agg)
            print(f"  population {year}: {len(agg)} neighborhoods", file=sys.stderr)
    return by_year


def build_conflict_percapita(incidents, population):
    """Normalize the conflict-incident counts into incidents per 1,000 inhabitants.

    For each conflict year, use that year's padró population as denominator; if
    it is missing, fall back to the most recent available population year.
    """
    pop_years = sorted(population.keys())
    by_year = {}
    for year, cells in incidents.items():
        pop = population.get(year)
        if pop is None:
            prior = [y for y in pop_years if y <= year] or pop_years
            pop = population.get(prior[-1], {}) if prior else {}
        out = {}
        for code, cell in cells.items():
            p = pop.get(code, 0)
            if p < 500:
                continue
            out[code] = {
                "name": cell["name"],
                "price": round(cell["price"] / p * 1000, 1),
                "source": "actual",
            }
        if out:
            by_year[year] = out
    return by_year


# ------------------------------------------------------------------
# 3) Notarial transaction counts (residential only) per neighborhood
#    Annual aggregate of monthly counts from notaris_compravendes_trans_tip_us
# ------------------------------------------------------------------
def build_transactions():
    resources = fetch_resources("notaris_compravendes_trans_tip_us")
    by_year = {}
    for r in resources:
        m = re.search(r"(20\d{2})", r.get("name", ""))
        if not m:
            continue
        year = int(m.group(1))
        try:
            raw = http_get(r["url"], cache_name=f"not_{year}.csv")
        except Exception as e:
            print(f"  transactions {year}: SKIP ({e})", file=sys.stderr)
            continue
        rows = parse_csv(raw)
        if not rows:
            continue
        header = [h.strip().strip('"') for h in rows[0]]
        try:
            i_barri = header.index("Codi_Barri")
            i_nbarri = header.index("Nom_Barri")
            i_use = header.index("Tipologia_Us_Desc")
            i_n = header.index("Nombre")
        except ValueError:
            continue
        agg = defaultdict(lambda: {"name": "", "n": 0})
        for row in rows[1:]:
            if len(row) <= max(i_barri, i_nbarri, i_use, i_n):
                continue
            if "Residencial" not in row[i_use]:
                continue
            try:
                n = int(row[i_n])
            except ValueError:
                continue
            code = two_digit(row[i_barri])
            agg[code]["name"] = row[i_nbarri].strip().strip('"')
            agg[code]["n"] += n
        out = {
            code: {"name": d["name"], "price": d["n"], "source": "actual"}
            for code, d in agg.items()
            if d["n"] > 0
        }
        if out:
            by_year[str(year)] = out
            print(f"  transactions {year}: {len(out)} neighborhoods", file=sys.stderr)
    return by_year


# ------------------------------------------------------------------
# 4) Load existing transacted-price (€/m²) from price_data.json
# ------------------------------------------------------------------
def load_transacted():
    with open(os.path.join(ROOT, "price_data.json"), encoding="utf-8") as f:
        d = json.load(f)
    return {"periods": d["periods"], "data": d["data"]}


# ------------------------------------------------------------------
# 5) Idealista monthly per-district (scraped from /historico/ pages),
#    calibrated to each barri using OD BCN overlap.
# ------------------------------------------------------------------
DISTRICT_SLUG = {
    '01': 'ciutat-vella', '02': 'eixample', '03': 'sants-montjuic',
    '04': 'les-corts', '05': 'sarria-sant-gervasi', '06': 'gracia',
    '07': 'horta-guinardo', '08': 'nou-barris', '09': 'sant-andreu',
    '10': 'sant-marti',
}


def parse_idealista_district(slug):
    path = os.path.join(ROOT, "raw_snapshots", "idealista_v2", f"{slug}.html")
    if not os.path.exists(path):
        return {}
    h = open(path, encoding="utf-8").read()
    rows = re.findall(
        r'data-sortable="(20\d{2}-\d{2}-01)"[^>]*>[^<]+</td>\s*'
        r'<td data-sortable="([0-9.]+)"',
        h)
    out = {}
    for d, v in rows:
        out[d] = float(v)
    return out


# ------------------------------------------------------------------
# Municipalities outside Barcelona city (e.g. Montgat, Maresme).
# Idealista publishes a monthly municipal asking series identical in
# format to the district /historico/ pages, so we reuse the same regex.
# The municipal value is the actual published figure (no barri ratio),
# and is injected into the `asking` indicator under its own map code.
# Snapshots live in raw_snapshots/idealista_municipis/<slug>.html.
# ------------------------------------------------------------------
MUNICIPI_SLUG = {"MG": "montgat"}
MUNICIPI_META = {"MG": {"name": "Montgat", "district": "Maresme"}}


def parse_idealista_municipi(slug):
    path = os.path.join(ROOT, "raw_snapshots", "idealista_municipis", f"{slug}.html")
    if not os.path.exists(path):
        return {}
    h = open(path, encoding="utf-8").read()
    rows = re.findall(
        r'data-sortable="(20\d{2}-\d{2}-01)"[^>]*>[^<]+</td>\s*'
        r'<td data-sortable="([0-9.]+)"',
        h)
    return {d: float(v) for d, v in rows}


def build_municipis(allowed_periods=None):
    """Return {map_code: {period: cell}} for whole municipalities.

    Injected into the `asking` indicator so they render on the same map.
    If ``allowed_periods`` is given, periods are clipped to it to keep the
    time-slider domain aligned with the Barcelona district backbone.
    """
    out = {}
    for code, slug in MUNICIPI_SLUG.items():
        series = parse_idealista_municipi(slug)
        if not series:
            print(f"  municipi {slug}: SKIP (no snapshot)", file=sys.stderr)
            continue
        meta = MUNICIPI_META[code]
        per = {}
        for d, v in series.items():
            if allowed_periods is not None and d not in allowed_periods:
                continue
            per[d] = {
                "name": meta["name"],
                "price": round(v, 1),
                "district": meta["district"],
                "ratio": 1.0,
                "ratio_source": "municipal_actual:idealista_press_historico",
                "source": "municipal_actual",
                "level": "municipality",
            }
        out[code] = per
        print(f"  municipi {slug}: {len(per)} months", file=sys.stderr)
    return out


def build_municipis_rent():
    """Return {map_code: {period: cell}} of municipal asking RENT (€/m²·month).

    Parses raw_snapshots/idealista_municipis/<slug>_rent.html. The municipal
    rent sample is sparse, so no period clipping is applied (this feeds a
    standalone `asking_rent` indicator, not the Barcelona backbone).
    """
    out = {}
    for code, slug in MUNICIPI_SLUG.items():
        series = parse_idealista_municipi(f"{slug}_rent")
        if not series:
            print(f"  municipi rent {slug}: SKIP (no snapshot)", file=sys.stderr)
            continue
        meta = MUNICIPI_META[code]
        per = {}
        for d, v in series.items():
            per[d] = {
                "name": meta["name"],
                "price": round(v, 2),
                "district": meta["district"],
                "source": "municipal_actual",
                "level": "municipality",
            }
        out[code] = per
        print(f"  municipi rent {slug}: {len(per)} months", file=sys.stderr)
    return out


def municipis_to_periods(by_code):
    """Pivot {code: {period: cell}} → {period: {code: cell}}."""
    out = {}
    for code, per in by_code.items():
        for period, cell in per.items():
            out.setdefault(period, {})[code] = cell
    return out


def _norm(s: str) -> str:
    import unicodedata as _ud
    s = _ud.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[\u2019']", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def _strip_article(s: str) -> str:
    return re.sub(r"^(el |la |l |les |els )", "", s)


# Idealista press tables sometimes group several BCN barris on one row.
# Map a normalised Idealista row name → list of BARRI codes that share the ratio.
_IDEALISTA_GROUPED = {
    _norm("Can Peguera - El Turó de la Peira"): ["46", "47"],
    _norm("Ciutat Meridiana - Torre Baró - Vallbona"): ["54", "55", "56"],
    _norm("Les Roquetes - Canyelles"): ["49", "50"],
    _norm("El Poble Sec - Parc de Montjuïc"): ["11"],
    _norm("La Marina del Port"): ["13"],
    _norm("El Gòtic"): ["02"],
    _norm("Sant Pere - Santa Caterina i la Ribera"): ["04"],
    _norm("Vallcarca i els Penitents"): ["29"],
    _norm("Vila de Gràcia"): ["31"],
    _norm("Vallvidrera - El Tibidabo i les Planes"): ["22"],
    _norm("Sant Gervasi - La Bonanova"): ["25"],
    _norm("Sant Gervasi - Galvany"): ["26"],
    _norm("L'Antiga Esquerra de l'Eixample"): ["08"],
    _norm("La Dreta de l'Eixample"): ["07"],
    _norm("La Nova Esquerra de l'Eixample"): ["09"],
    _norm("El Camp d'En Grassot i Gràcia Nova"): ["32"],
    _norm("La Font d'En Fargues"): ["36"],
    _norm("El Besòs"): ["70"],
}


def _resolve_barri_codes(row_name, name_to_code):
    """Map an Idealista row name to a list of BARRI codes."""
    n = _norm(row_name)
    if n in _IDEALISTA_GROUPED:
        return _IDEALISTA_GROUPED[n]
    if n in name_to_code:
        return [name_to_code[n]]
    n2 = _strip_article(n)
    return [c for k, c in name_to_code.items() if _strip_article(k) == n2]


def _ym_to_ord(ymd):
    """Convert 'YYYY-MM-01' (or 'YYYY-MM-DD') to a comparable ordinal (months since 0)."""
    y, m = int(ymd[:4]), int(ymd[5:7])
    return y * 12 + (m - 1)


def _interpolate_ratio(anchors, period):
    """anchors: sorted list of (date 'YYYY-MM-01', ratio, source).
    Returns interpolated ratio at `period`, or None if no anchors."""
    if not anchors:
        return None
    t = _ym_to_ord(period)
    if t <= _ym_to_ord(anchors[0][0]):
        return anchors[0][1]
    if t >= _ym_to_ord(anchors[-1][0]):
        return anchors[-1][1]
    for i in range(len(anchors) - 1):
        a, b = anchors[i], anchors[i + 1]
        ta, tb = _ym_to_ord(a[0]), _ym_to_ord(b[0])
        if ta <= t <= tb:
            if tb == ta:
                return a[1]
            frac = (t - ta) / (tb - ta)
            return a[1] + frac * (b[1] - a[1])
    return anchors[-1][1]


def collect_ratio_anchors(asking_actual, district_series):
    """Return {barri_code: [(date, ratio, source), ...]} sorted by date.

    Sources merged:
      - 'odbcn_<year>'              : OD BCN annual barri / yearly-mean of Idealista district
      - 'idealista_wayback_<ts>'    : Wayback per-barri table snapshot
      - 'idealista_live_2026_05'    : current per-barri table
    """
    geo = json.load(open(os.path.join(ROOT, "barris.geojson"), encoding="utf-8"))
    name_to_code = {}
    code_to_district = {}
    for feat in geo["features"]:
        p = feat["properties"]
        code = two_digit(p["BARRI"])
        name_to_code[_norm(p["NOM"])] = code
        code_to_district[code] = two_digit(p["DISTRICTE"])

    anchors = {code: [] for code in code_to_district}

    # 1) OD BCN 2009-2015 actuals
    for year, year_data in asking_actual.items():
        for code, cell in year_data.items():
            if not cell or not cell.get("price"):
                continue
            dist = code_to_district.get(code)
            if not dist:
                continue
            dser = district_series.get(dist, {})
            d_year_vals = [v for d, v in dser.items() if d.startswith(str(year))]
            if not d_year_vals:
                continue
            d_avg = sum(d_year_vals) / len(d_year_vals)
            if d_avg <= 0:
                continue
            anchors[code].append(
                (f"{year}-07-01",  # mid-year as anchor
                 cell["price"] / d_avg,
                 f"odbcn_{year}"))

    # 2) Idealista Wayback per-barri snapshots
    wb_path = os.path.join(ROOT, "raw_data", "idealista_wayback_history.json")
    if os.path.exists(wb_path):
        wb = json.load(open(wb_path))
        for slug, snaps in wb.items():
            for ts, snap in snaps.items():
                rp = snap.get("ref_period")
                d_price = snap.get("district_summary", {}).get("price")
                if not rp or not d_price:
                    continue
                for row in snap.get("barris", []):
                    if not row.get("price"):
                        continue
                    ratio = row["price"] / d_price
                    for code in _resolve_barri_codes(row["name"], name_to_code):
                        anchors[code].append(
                            (rp, ratio, f"idealista_wayback_{ts}"))

    # 3) Idealista live press table (most recent)
    live_path = os.path.join(ROOT, "raw_data", "idealista_barri_table.json")
    if os.path.exists(live_path):
        live = json.load(open(live_path))
        for slug, info in live.items():
            rp = info.get("ref_period")
            d_price = info.get("district_summary", {}).get("price")
            if not rp or not d_price:
                continue
            captured = info.get("captured_at", "live")
            for row in info.get("barris", []):
                if not row.get("price"):
                    continue
                ratio = row["price"] / d_price
                for code in _resolve_barri_codes(row["name"], name_to_code):
                    anchors[code].append(
                        (rp, ratio, f"idealista_live_{captured}"))

    # 4) Sort and dedupe (same period → keep latest source by tie-break order:
    #    live > wayback > odbcn).
    src_priority = {"idealista_live": 3, "idealista_wayback": 2, "odbcn": 1}
    def _src_rank(src):
        for k, v in src_priority.items():
            if src.startswith(k):
                return v
        return 0

    cleaned = {}
    for code, lst in anchors.items():
        # group by period
        by_period = {}
        for date, ratio, src in lst:
            cur = by_period.get(date)
            if cur is None or _src_rank(src) > _src_rank(cur[2]):
                by_period[date] = (date, ratio, src)
        cleaned[code] = sorted(by_period.values(), key=lambda x: _ym_to_ord(x[0]))
    return cleaned


def build_asking_idealista_monthly(asking_actual):
    geo = json.load(open(os.path.join(ROOT, "barris.geojson"), encoding="utf-8"))
    barri_to_district = {}
    barri_to_name = {}
    for f in geo["features"]:
        p = f["properties"]
        barri_to_district[two_digit(p["BARRI"])] = two_digit(p["DISTRICTE"])
        barri_to_name[two_digit(p["BARRI"])] = p["NOM"]

    district_series = {dc: parse_idealista_district(slug)
                       for dc, slug in DISTRICT_SLUG.items()}

    anchors_by_barri = collect_ratio_anchors(asking_actual, district_series)

    out = {}
    n_with_anchors = n_proxy = 0
    anchor_counts = []
    for barri, dist in barri_to_district.items():
        dser = district_series.get(dist, {})
        if not dser:
            continue
        anchors = anchors_by_barri.get(barri, [])
        if anchors:
            n_with_anchors += 1
        else:
            n_proxy += 1
        anchor_counts.append(len(anchors))
        anchor_summary = ";".join(f"{a[0]}={a[1]:.3f}({a[2]})" for a in anchors) if anchors else ""

        per = {}
        for d, v in dser.items():
            ratio = _interpolate_ratio(anchors, d)
            if ratio is None:
                ratio = 1.0
                src_tag = "district_proxy_no_calibration"
            else:
                # Tag per-period source: which anchor pair was used?
                t = _ym_to_ord(d)
                if t <= _ym_to_ord(anchors[0][0]):
                    src_tag = f"extrapolated_before:{anchors[0][2]}"
                elif t >= _ym_to_ord(anchors[-1][0]):
                    src_tag = f"extrapolated_after:{anchors[-1][2]}"
                else:
                    pair = None
                    for i in range(len(anchors) - 1):
                        if _ym_to_ord(anchors[i][0]) <= t <= _ym_to_ord(anchors[i + 1][0]):
                            pair = (anchors[i][2], anchors[i + 1][2]); break
                    src_tag = f"interp:{pair[0]}|{pair[1]}" if pair else "interp"
            per[d] = {
                "name": barri_to_name[barri],
                "price": round(v * ratio, 1),
                "district": DISTRICT_SLUG[dist],
                "ratio": round(ratio, 4),
                "ratio_source": src_tag,
                "source": "calibrated" if ratio != 1.0 else "district_proxy",
            }
        # Attach anchor list to one cell (the latest period) for reference, but keep cells small.
        out[barri] = per

    avg = sum(anchor_counts) / len(anchor_counts) if anchor_counts else 0
    print(f"  ratios: {n_with_anchors} barris with anchors (avg {avg:.1f} per barri), "
          f"{n_proxy} uncalibrated", file=sys.stderr)
    return out


def asking_idealista_to_periods(by_barri):
    """Pivot {barri: {period: cell}} → {period: {barri: cell}}"""
    out = {}
    for barri, per in by_barri.items():
        for period, cell in per.items():
            out.setdefault(period, {})[barri] = cell
    return out


def load_fotocasa():
    """Load raw_data/fotocasa_barri_history.json and pivot into period→barri grids.
    Returns dict with two indicators: 'fotocasa_sale_annual' and 'fotocasa_sale_monthly'.
    Each cell carries level ('barri'|'district') so the UI can warn the user.
    """
    path = os.path.join(ROOT, "raw_data", "fotocasa_barri_history.json")
    if not os.path.exists(path):
        return None, None, None, None
    with open(path) as f:
        raw = json.load(f)

    annual: dict[str, dict] = {}
    monthly: dict[str, dict] = {}
    rent_annual: dict[str, dict] = {}
    rent_monthly: dict[str, dict] = {}

    for code, info in raw.items():
        level = info.get("level", "miss")
        slug = info.get("fotocasa_slug")
        label = info.get("fotocasa_label")
        for series_var, target in (("ysd", annual), ("msd", monthly),
                                   ("yrd", rent_annual), ("mrd", rent_monthly)):
            for pt in info.get("data", {}).get(series_var, []):
                p = pt["period"]
                cell = {
                    "price": pt["value"],
                    "level": level,
                    "fotocasa_slug": slug,
                    "fotocasa_label": label,
                }
                target.setdefault(p, {})[code] = cell
    return annual, monthly, rent_annual, rent_monthly


def _median(values):
    values = sorted(values)
    if not values:
        return None
    mid = len(values) // 2
    if len(values) % 2:
        return values[mid]
    return (values[mid - 1] + values[mid]) / 2


def _ord_to_period(value):
    year, month = divmod(value, 12)
    return f"{year:04d}-{month + 1:02d}-01"


def _weighted_median(observations):
    ordered = sorted(observations, key=lambda item: item["adjusted"])
    midpoint = sum(item["weight"] for item in ordered) / 2
    cumulative = 0
    for item in ordered:
        cumulative += item["weight"]
        if cumulative >= midpoint:
            return item["adjusted"]
    return ordered[-1]["adjusted"]


def _confidence(observations, estimate):
    total_weight = sum(item["weight"] for item in observations)
    strength = min(1.0, total_weight / 2.4)
    if len(observations) > 1:
        deviations = [abs(item["adjusted"] - estimate) / estimate
                      for item in observations]
        disagreement = _median(deviations) or 0
    else:
        disagreement = 0
    score = (0.30 + 0.65 * strength) * (1 - min(0.45, disagreement * 1.5))
    value = round(max(0.15, score) * 100)
    level = "high" if value >= 75 else "medium" if value >= 50 else "low"
    return value, level, round(disagreement * 100, 1)


def _fotocasa_sale_bias(asking, foto_annual, foto_monthly):
    """Return per-barri factors that put Fotocasa onto the Idealista scale."""
    ratios_by_code = defaultdict(list)
    all_ratios = []

    def collect(period, cells):
        idealista_cells = asking.get(period, {})
        for code, foto_cell in cells.items():
            idealista_cell = idealista_cells.get(code)
            if not idealista_cell:
                continue
            fp = foto_cell.get("price")
            ip = idealista_cell.get("price")
            if fp and ip and 0.4 <= ip / fp <= 2.5:
                ratio = ip / fp
                ratios_by_code[code].append(ratio)
                all_ratios.append(ratio)

    for period, cells in foto_monthly.items():
        collect(period, cells)
    for period, cells in foto_annual.items():
        collect(f"{period[:4]}-{period[5:7]}-01", cells)

    global_ratio = _median(all_ratios) or 1.0
    factors = {}
    for code, ratios in ratios_by_code.items():
        local_ratio = _median(ratios)
        local_weight = len(ratios) / (len(ratios) + 5)
        factors[code] = local_ratio * local_weight + global_ratio * (1 - local_weight)
    return factors, global_ratio


def build_buy_consensus(asking, transacted, foto_annual, foto_monthly):
    """Build a monthly robust €/m² estimate from independent buy-price signals."""
    foto_bias, global_foto_bias = _fotocasa_sale_bias(
        asking, foto_annual, foto_monthly)

    foto_annual_monthly = {}
    for period, cells in foto_annual.items():
        normalized = f"{period[:4]}-{period[5:7]}-01"
        foto_annual_monthly.setdefault(normalized, {}).update(cells)

    transacted_monthly = {}
    for quarter, cells in transacted["data"].items():
        year, quarter_number = quarter.split("-Q")
        first_month = (int(quarter_number) - 1) * 3 + 1
        for month in range(first_month, first_month + 3):
            transacted_monthly[f"{year}-{month:02d}-01"] = cells

    # Keep the consensus on the complete Idealista monthly backbone. Fotocasa
    # can publish a partial month slightly earlier, but that would leave holes.
    periods = sorted(asking)
    out = {}
    for period in periods:
        codes = (set(asking.get(period, {}))
                 | set(foto_monthly.get(period, {}))
                 | set(foto_annual_monthly.get(period, {}))
                 | set(transacted_monthly.get(period, {})))
        period_cells = {}
        for code in codes:
            observations = []
            idealista = asking.get(period, {}).get(code)
            if idealista and idealista.get("price"):
                is_proxy = idealista.get("source") == "district_proxy"
                observations.append({
                    "source": "idealista",
                    "raw": idealista["price"],
                    "adjusted": idealista["price"],
                    "weight": 0.45 if is_proxy else 0.85,
                    "level": "district" if is_proxy else "barri_model",
                })

            foto = foto_monthly.get(period, {}).get(code)
            foto_frequency = "monthly"
            if not foto:
                foto = foto_annual_monthly.get(period, {}).get(code)
                foto_frequency = "annual"
            if foto and foto.get("price"):
                factor = foto_bias.get(code, global_foto_bias)
                is_proxy = foto.get("level") == "district"
                base_weight = 1.0 if foto_frequency == "monthly" else 0.65
                observations.append({
                    "source": f"fotocasa_{foto_frequency}",
                    "raw": foto["price"],
                    "adjusted": foto["price"] * factor,
                    "weight": base_weight * (0.45 if is_proxy else 1.0),
                    "level": foto.get("level", "unknown"),
                    "calibration": factor,
                })

            sold = transacted_monthly.get(period, {}).get(code)
            if sold and sold.get("price"):
                is_estimated = str(sold.get("source", "")).startswith("estimated")
                observations.append({
                    "source": "transacted",
                    "raw": sold["price"],
                    "adjusted": sold["price"],
                    "weight": 0.5 if is_estimated else 1.2,
                    "level": "estimated" if is_estimated else "barri",
                })

            if not observations:
                continue
            estimate = _weighted_median(observations)
            confidence, confidence_level, spread = _confidence(
                observations, estimate)
            reference = idealista or foto or sold
            period_cells[code] = {
                "name": reference.get("name") or reference.get("fotocasa_label") or code,
                "price": round(estimate, 1),
                "district": reference.get("district", ""),
                "source": "consensus",
                "level": "barri" if any(
                    item["level"] in ("barri", "barri_model")
                    for item in observations) else "district",
                "confidence": confidence,
                "confidence_level": confidence_level,
                "spread_pct": spread,
                "components": [{
                    "source": item["source"],
                    "value": round(item["raw"], 1),
                    "adjusted": round(item["adjusted"], 1),
                    "weight": round(item["weight"], 2),
                    "level": item["level"],
                } for item in observations],
            }
        if period_cells:
            out[period] = period_cells
    return out


def build_rent_consensus(foto_annual, foto_monthly):
    """Build monthly €/month rent estimates without inventing floor-area data."""
    geo = json.load(open(os.path.join(ROOT, "barris.geojson"), encoding="utf-8"))
    meta = {}
    for feature in geo["features"]:
        props = feature["properties"]
        code = two_digit(props["BARRI"])
        meta[code] = {
            "name": props["NOM"],
            "district": DISTRICT_SLUG.get(two_digit(props["DISTRICTE"]), ""),
        }

    annual_by_code = defaultdict(list)
    for period, cells in foto_annual.items():
        normalized = f"{period[:4]}-{period[5:7]}-01"
        for code, cell in cells.items():
            if cell.get("price"):
                annual_by_code[code].append((normalized, cell))
    for points in annual_by_code.values():
        points.sort(key=lambda item: item[0])

    direct_by_code = defaultdict(dict)
    for period, cells in foto_monthly.items():
        for code, cell in cells.items():
            direct_by_code[code][period] = cell

    all_dates = [period for points in annual_by_code.values() for period, _ in points]
    all_dates.extend(foto_monthly.keys())
    if not all_dates:
        return {}

    periods = [_ord_to_period(value) for value in range(
        min(_ym_to_ord(period) for period in all_dates),
        max(_ym_to_ord(period) for period in all_dates) + 1)]
    out = {}
    for period in periods:
        period_cells = {}
        for code in set(annual_by_code) | set(direct_by_code):
            direct = direct_by_code.get(code, {}).get(period)
            value = None
            level = None
            temporal = None
            if direct:
                value = direct["price"]
                level = direct.get("level", "unknown")
                temporal = "monthly_actual"
            else:
                points = annual_by_code.get(code, [])
                target = _ym_to_ord(period)
                for index, (left_period, left_cell) in enumerate(points):
                    left_ord = _ym_to_ord(left_period)
                    if target == left_ord:
                        value = left_cell["price"]
                        level = left_cell.get("level", "unknown")
                        temporal = "annual_actual"
                        break
                    if index + 1 >= len(points):
                        continue
                    right_period, right_cell = points[index + 1]
                    right_ord = _ym_to_ord(right_period)
                    if left_ord < target < right_ord:
                        fraction = (target - left_ord) / (right_ord - left_ord)
                        value = (left_cell["price"]
                                 + (right_cell["price"] - left_cell["price"]) * fraction)
                        level = ("district" if "district" in (
                            left_cell.get("level"), right_cell.get("level"))
                                 else "barri")
                        temporal = "annual_interpolated"
                        break
                if value is None and points:
                    last_period, last_cell = points[-1]
                    months_old = target - _ym_to_ord(last_period)
                    if 0 < months_old <= 6:
                        value = last_cell["price"]
                        level = last_cell.get("level", "unknown")
                        temporal = "annual_carried_forward"
            if value is None:
                continue

            if temporal == "monthly_actual":
                confidence = 70 if level == "barri" else 45
            elif temporal == "annual_actual":
                confidence = 58 if level == "barri" else 38
            elif temporal == "annual_interpolated":
                confidence = 48 if level == "barri" else 30
            else:
                confidence = 35 if level == "barri" else 22
            confidence_level = (
                "high" if confidence >= 75 else "medium" if confidence >= 50 else "low")
            info = meta.get(code, {})
            period_cells[code] = {
                "name": info.get("name", code),
                "price": round(value, 1),
                "district": info.get("district", ""),
                "source": "consensus",
                "level": level,
                "confidence": confidence,
                "confidence_level": confidence_level,
                "spread_pct": 0,
                "components": [{
                    "source": "fotocasa_rent",
                    "value": round(value, 1),
                    "adjusted": round(value, 1),
                    "weight": 1.0 if temporal == "monthly_actual" else 0.6,
                    "level": level,
                    "temporal": temporal,
                }],
            }
        if period_cells:
            out[period] = period_cells
    return out


def main():
    print("Building Idealista asking-prices indicator...", file=sys.stderr)
    asking = build_asking()
    print("Building cadastral indicator...", file=sys.stderr)
    cadastral = build_cadastral()
    print("Building notarial transactions indicator...", file=sys.stderr)
    txns = build_transactions()

    print("Building Guardia Urbana conflict-incidents indicator...", file=sys.stderr)
    incidents = build_incidents()

    print("Building padró population (for per-capita normalization)...", file=sys.stderr)
    population = build_population(incidents.keys())
    conflict_pc = build_conflict_percapita(incidents, population)

    transacted = load_transacted()

    print("Building Idealista monthly indicator (Sant-Andreu/etc districts)...", file=sys.stderr)
    asking_idealista = build_asking_idealista_monthly(asking)

    print("Injecting whole-municipality series (Montgat, ...)...", file=sys.stderr)
    _bcn_periods = {p for byc in asking_idealista.values() for p in byc}
    asking_idealista.update(build_municipis(allowed_periods=_bcn_periods))

    print("Building municipal rent series (Montgat, ...)...", file=sys.stderr)
    municipis_rent = build_municipis_rent()

    print("Loading Fotocasa indice-precio-vivienda data...", file=sys.stderr)
    foto_annual, foto_monthly, foto_rent_annual, foto_rent_monthly = load_fotocasa()

    print("Building consensus buy and rent indicators...", file=sys.stderr)
    buy_consensus = build_buy_consensus(
        asking_idealista_to_periods(asking_idealista),
        transacted,
        foto_annual or {},
        foto_monthly or {},
    )
    rent_consensus = build_rent_consensus(
        foto_rent_annual or {},
        foto_rent_monthly or {},
    )

    indicators = {
        "buy_consensus": {
            "label": "Global buy estimate — consensus (€/m²)",
            "unit": "€/m²",
            "description": ("Monthly robust estimate combining transacted prices with bias-adjusted "
                            "Idealista and Fotocasa asking prices. Neighborhood observations receive "
                            "more weight than district proxies; annual observations receive less weight "
                            "than monthly ones. Each cell includes components, disagreement and a "
                            "confidence score."),
            "granularity": "monthly",
            "source_id": "consensus_methodology",
            "periods": sorted(buy_consensus),
            "data": buy_consensus,
        },
        "rent_consensus": {
            "label": "Global rent estimate — granular (€/month)",
            "unit": "€/month",
            "description": ("Monthly neighborhood rent estimate in €/month. Direct Fotocasa monthly "
                            "observations are preferred; gaps between annual neighborhood observations "
                            "are linearly interpolated. Idealista municipal rent is not mixed in because "
                            "it uses €/m²/month and currently covers only Montgat. Confidence is lower "
                            "for annual interpolation and district proxies."),
            "granularity": "monthly",
            "source_id": "consensus_methodology",
            "periods": sorted(rent_consensus),
            "data": rent_consensus,
        },
        "transacted": {
            "label": "Transacted price (€/m²)",
            "unit": "€/m²",
            "description": "Average sale price per built m², from notarial records.",
            "granularity": "quarterly",
            "source_id": "opendatabcn_compravenda",
            "periods": transacted["periods"],
            "data": transacted["data"],
        },
        "asking": {
            "label": "Asking — Idealista (distrito × ratio barri, mensual)",
            "unit": "€/m²",
            "description": ("Monthly asking price per barri (Idealista, 2008-06 → 2026-04). "
                            "District backbone scraped live (Playwright MCP) from "
                            "idealista.com /historico/. Per-barri values = district × ratio(t), "
                            "where ratio(t) is linearly interpolated between anchor points "
                            "from: OD BCN annual actuals (2009-2015), Idealista Wayback per-barri "
                            "snapshots (2022-2026), and the live Idealista press table (2026-04). "
                            "Ratios extend constantly outside the anchor range. Avg 6.3 anchors "
                            "per barri; 6 of 73 barris have no data and use district value as proxy. "
                            "See `ratio_source` per cell for the exact anchors used."),
            "granularity": "monthly",
            "source_id": "idealista_press_historico",
            "periods": sorted({p for byc in asking_idealista.values() for p in byc}),
            "data": asking_idealista_to_periods(asking_idealista),
        },
        "asking_2009_2015": {
            "label": "Asking — OD BCN annual (legacy 2009-2015)",
            "unit": "€/m²",
            "description": ("Discontinued Open Data BCN dataset habitatges-2na-ma "
                            "(annual €/m² per barri, 2009-2015). Kept for reference / calibration."),
            "granularity": "annual",
            "source_id": "opendatabcn_2na_ma",
            "periods": sorted(asking.keys()),
            "data": asking,
        },
        "cadastral": {
            "label": "Cadastral unit value (€/m²)",
            "unit": "€/m²",
            "description": "Average official cadastral unit value (€/m²) per neighborhood (tax-assessment value, typically below market price).",
            "granularity": "annual",
            "source_id": "opendatabcn_cadastre_valor",
            "periods": sorted(cadastral.keys()),
            "data": cadastral,
        },
        "transactions": {
            "label": "Residential sales (count/year)",
            "unit": "transactions",
            "description": "Annual count of residential property sale transactions, from notarial records.",
            "granularity": "annual",
            "source_id": "opendatabcn_notaris",
            "periods": sorted(txns.keys()),
            "data": txns,
        },
        "conflict": {
            "label": "Conflictividad — incidentes GUB (año)",
            "unit": "incidentes",
            "description": ("Recuento anual de incidentes de convivencia/conflicto gestionados por la "
                            "Guardia Urbana por barri (Open Data BCN, incidents-gestionats-gub). Solo se "
                            "incluyen categorías relevantes para un vecino: convivència veïnal, actividades "
                            "molestas en espacios públicos, peleas, incidencias/infracciones/controles de "
                            "locales, venta ambulante, ocupación de espacios públicos, espectáculos en la "
                            "vía pública, molestias por generadores y atentados. Se excluyen tráfico, "
                            "aparcamiento, meteorología y administrativos. OJO: son recuentos absolutos, "
                            "no per cápita, por lo que barris grandes o muy céntricos tienden a valores más "
                            "altos; úsese para comparar tendencias y detectar puntos calientes, no como "
                            "tasa por habitante."),
            "granularity": "annual",
            "source_id": "opendatabcn_gub_incidents",
            "periods": sorted(incidents.keys()),
            "data": incidents,
        },
        "conflict_pc": {
            "label": "Conflictividad per cápita (/1.000 hab)",
            "unit": "inc/1000hab",
            "description": ("Incidentes de convivencia/conflicto de la Guardia Urbana por barri "
                            "NORMALIZADOS por población (padró municipal): incidentes por 1.000 "
                            "habitantes/año. Mismas categorías que el indicador 'Conflictividad' "
                            "(convivència veïnal, actividades molestas, peleas, locales, venta "
                            "ambulante, ocupación de espacios públicos, etc.). Al dividir por "
                            "habitantes, es la métrica JUSTA para comparar barris entre sí "
                            "(elimina el sesgo de tamaño/densidad de las cifras absolutas). "
                            "Barris con <500 hab se omiten. Denominador: padró del mismo año."),
            "granularity": "annual",
            "source_id": "opendatabcn_gub_incidents",
            "periods": sorted(conflict_pc.keys()),
            "data": conflict_pc,
        },
    }

    if municipis_rent:
        rent_data = municipis_to_periods(municipis_rent)
        indicators["asking_rent"] = {
            "label": "Alquiler — Idealista municipal (€/m²·mes)",
            "unit": "€/m²·mes",
            "description": ("Monthly asking RENT per m² for whole municipalities outside "
                            "Barcelona city (Idealista sala de prensa /alquiler/.../historico/). "
                            "Currently: Montgat (Maresme). The municipal rent sample is small, "
                            "so the series is sparse and its most recent reliable point predates "
                            "the sale series. Only municipalities appear on the map for this "
                            "indicator; Barcelona barris are not covered here."),
            "granularity": "monthly",
            "source_id": "idealista_press_historico",
            "periods": sorted(rent_data.keys()),
            "data": rent_data,
        }

    if foto_annual:
        indicators["fotocasa_sale_annual"] = {
            "label": "Asking price — Fotocasa annual (€/m²)",
            "unit": "€/m²",
            "description": ("Annual average asking sale price per barri, scraped from "
                            "fotocasa.es/indice-precio-vivienda/barcelona-capital/<barri>. "
                            "Each cell tags 'level' = 'barri' (real per-barri data) or "
                            "'district' (Fotocasa has no page for that barri, district value used as proxy)."),
            "granularity": "annual",
            "source_id": "fotocasa_indice",
            "periods": sorted(foto_annual.keys()),
            "data": foto_annual,
        }
    if foto_monthly:
        indicators["fotocasa_sale_monthly"] = {
            "label": "Asking price — Fotocasa monthly (€/m², last 13 months)",
            "unit": "€/m²",
            "description": ("Monthly asking price per barri (rolling last 13 months), from Fotocasa. "
                            "Cells tagged with level='barri' or 'district' (proxy)."),
            "granularity": "monthly",
            "source_id": "fotocasa_indice",
            "periods": sorted(foto_monthly.keys()),
            "data": foto_monthly,
        }
    if foto_rent_annual:
        indicators["fotocasa_rent_annual"] = {
            "label": "Rent — Fotocasa annual (€/month)",
            "unit": "€/month",
            "description": "Annual average asking rent per barri (Fotocasa). level='barri' or 'district' proxy.",
            "granularity": "annual",
            "source_id": "fotocasa_indice",
            "periods": sorted(foto_rent_annual.keys()),
            "data": foto_rent_annual,
        }
    if foto_rent_monthly:
        indicators["fotocasa_rent_monthly"] = {
            "label": "Rent — Fotocasa monthly (€/month, last 13 months)",
            "unit": "€/month",
            "description": "Monthly asking rent per barri rolling 13 months (Fotocasa). level='barri' or 'district' proxy.",
            "granularity": "monthly",
            "source_id": "fotocasa_indice",
            "periods": sorted(foto_rent_monthly.keys()),
            "data": foto_rent_monthly,
        }

    sources = [
        {
            "id": "consensus_methodology",
            "title": "Barcelona Housing Atlas — consensus methodology",
            "publisher": "Barcelona Housing Atlas",
            "url": "https://github.com/dnaranjo89/barcelona-housing",
            "license": "MIT (methodology; underlying data retains source terms)",
            "indicator": "buy_consensus / rent_consensus",
            "coverage": "Monthly, using the available source periods",
            "note": ("Robust weighted-median buy estimate with source-bias calibration and "
                     "granularity-aware weights. Rent preserves Fotocasa's €/month unit and "
                     "interpolates only between observed annual points; incompatible €/m²/month "
                     "municipal data is not silently converted."),
        },
        {
            "id": "opendatabcn_compravenda",
            "title": "Open Data BCN — Real-estate market: sale prices (notarial records)",
            "publisher": "Ajuntament de Barcelona",
            "url": "https://opendata-ajuntament.barcelona.cat/data/en/dataset/est-mercat-immobiliari-compravenda-preu-mitja-trimestral",
            "scrape_via": "github.com/lucaabdu/housepricesbcn (R scraper) — bcn_house_prices_2019_2022.csv",
            "license": "CC-BY 4.0",
            "indicator": "transacted",
            "coverage": "2019-Q1 → 2025-Q4 (post-2022 quarters use district/city-trend extrapolation)",
        },
        {
            "id": "opendatabcn_2na_ma",
            "title": "Open Data BCN — Homes for sale, average asking price (€/m²) — Idealista",
            "publisher": "Ajuntament de Barcelona (data sourced from Idealista.com)",
            "url": "https://opendata-ajuntament.barcelona.cat/data/en/dataset/habitatges-2na-ma",
            "license": "CC-BY 4.0",
            "indicator": "asking",
            "coverage": "annual, 2009-2018",
            "note": "Series interrupted in 2018; granularity per neighborhood (barri).",
        },
        {
            "id": "opendatabcn_cadastre_valor",
            "title": "Open Data BCN — Cadastral values of housing premises",
            "publisher": "Ajuntament de Barcelona / Dirección General del Catastro",
            "url": "https://opendata-ajuntament.barcelona.cat/data/en/dataset/est-cadastre-habitatges-valor-cadastral",
            "license": "CC-BY 4.0",
            "indicator": "cadastral",
            "coverage": "annual, 2018-2026 (depends on availability)",
            "note": "Aggregated from census-section rows by averaging unit values within each neighborhood.",
        },
        {
            "id": "opendatabcn_notaris",
            "title": "Open Data BCN — Real-estate transactions by use (notarial records)",
            "publisher": "Ajuntament de Barcelona",
            "url": "https://opendata-ajuntament.barcelona.cat/data/en/dataset/notaris_compravendes_trans_tip_us",
            "license": "CC-BY 4.0",
            "indicator": "transactions",
            "coverage": "annual, 2021-2026 (residential only)",
            "note": "Monthly data summed to annual; '..' marks suppressed for confidentiality and ignored.",
        },
        {
            "id": "opendatabcn_gub_incidents",
            "title": "Open Data BCN — Incidents gestionats per la Guàrdia Urbana",
            "publisher": "Ajuntament de Barcelona (Guàrdia Urbana)",
            "url": "https://opendata-ajuntament.barcelona.cat/data/es/dataset/incidents-gestionats-gub",
            "license": "CC-BY 4.0",
            "indicator": "conflict",
            "coverage": "annual, 2010-2025 (conflict/nuisance categories only)",
            "note": ("Monthly incidents summed to annual per barri. Only quality-of-life / civic-conflict "
                     "categories are kept (convivència veïnal, activitats molestes, baralles, incidències de "
                     "locals, venda ambulant, ocupacions d'espais públics, etc.); traffic, parking, weather "
                     "and administrative categories are excluded. Feeds two indicators: absolute counts "
                     "('conflict') and per-capita rate ('conflict_pc', ÷ padró population). Note: 'baralles' "
                     "is only geocoded to barri in 3 districts (Ciutat Vella, Eixample, Sants-Montjuïc), so "
                     "the aggregate of all conflict categories is used for citywide comparison, not fights alone."),
        },
        {
            "id": "opendatabcn_padro",
            "title": "Open Data BCN — Padró municipal d'habitants (població per barri)",
            "publisher": "Ajuntament de Barcelona",
            "url": "https://opendata-ajuntament.barcelona.cat/data/es/dataset/pad_mdbas_sexe",
            "license": "CC-BY 4.0",
            "indicator": "conflict_pc",
            "coverage": "annual (Jan 1), used as denominator for the per-capita conflict rate",
            "note": "Census-section rows summed to barri; used only to normalize the conflict indicator into incidents per 1,000 inhabitants.",
        },
        {
            "id": "idealista_press_historico",
            "title": "Idealista — Sala de prensa, evolución histórica de precios (por distrito)",
            "publisher": "Idealista S.A.",
            "url": "https://www.idealista.com/sala-de-prensa/informes-precio-vivienda/venta/cataluna/barcelona-provincia/barcelona/",
            "license": "Idealista terms (educational/non-commercial citation)",
            "indicator": "asking_idealista_monthly",
            "coverage": "monthly, ~2009-04 → 2026-04 (per district), one-off scrape via Wayback Machine",
            "note": "Idealista only publishes per-district pages, not per-barri. The per-barri value at time t = district(t) × ratio(t), where ratio(t) is linearly interpolated between anchor points from OD BCN 2009-2015 actuals, Idealista Wayback per-barri snapshots (2022-2026), and the live 2026-04 press table. Outside the anchor range the ratio is constant. See `ratio_source` per cell.",
        },
        {
            "id": "idealista_press",
            "title": "Idealista — Press room: housing price reports",
            "publisher": "Idealista S.A.",
            "url": "https://www.idealista.com/sala-de-prensa/informes-precio-vivienda/",
            "license": "Idealista terms (educational/non-commercial citation)",
            "indicator": "asking",
            "coverage": "monthly, 2008→present at city/district granularity (4 of 10 districts captured)",
            "note": ("See idealista_districts_sale_history.csv and idealista_barcelona_city_sale_history.csv. "
                     "Whole municipalities outside BCN city (e.g. Montgat, Maresme) are captured from the "
                     "same /historico/ pages and stored in raw_snapshots/idealista_municipis/; their actual "
                     "municipal €/m² (no barri ratio, level='municipality') is injected into the `asking` "
                     "indicator so they render on the map alongside the 73 barris."),
        },
        {
            "id": "github_housepricesbcn",
            "title": "GitHub — lucaabdu/housepricesbcn (pre-scraped CSV)",
            "publisher": "Luca Abdu (third-party)",
            "url": "https://github.com/lucaabdu/housepricesbcn",
            "license": "see repository",
            "indicator": "transacted",
            "coverage": "quarterly 2019-2022 — basis for the transacted indicator before extrapolation.",
        },
        {
            "id": "fotocasa_indice",
            "title": "Fotocasa — Índice de precio de vivienda por barrio",
            "publisher": "Adevinta Spain S.L.U. (Fotocasa)",
            "url": "https://www.fotocasa.es/indice-precio-vivienda/barcelona-capital/",
            "license": "Public web data — educational/non-commercial citation",
            "indicator": "fotocasa_sale_annual / fotocasa_sale_monthly / fotocasa_rent_annual / fotocasa_rent_monthly",
            "coverage": "Annual €/m² 2013-2025 (variable per barri, typically 5-10 yearly points). Monthly: rolling last 13 months (~2025-04 → 2026-04). Same for rent.",
            "note": ("Decoded inline JS variables ysd/msd/yrd/mrd (base64-encoded JSON) on each /indice-precio-vivienda/<slug> page. "
                     "66 of 73 barris have a native barri page; the remaining 7 fall back to district-level data "
                     "(marked level='district' in each cell). Barris using district proxy: "
                     "Sant Pere Santa Caterina i la Ribera, el Poble-sec, la Marina de Port, "
                     "Vallvidrera el Tibidabo i les Planes, Sant Gervasi - la Bonanova, "
                     "el Putxet i el Farró, Montbau."),
        },
    ]

    out = {
        "generated_from": "build_data.py",
        "sources": sources,
        "indicators": indicators,
    }

    out_path = os.path.join(ROOT, "datasets.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(f"Wrote {out_path}", file=sys.stderr)

    # Quick summary
    for k, v in indicators.items():
        print(f"  {k}: {len(v['periods'])} periods, "
              f"{sum(len(v['data'].get(p, {})) for p in v['periods'])} cells", file=sys.stderr)


if __name__ == "__main__":
    main()
