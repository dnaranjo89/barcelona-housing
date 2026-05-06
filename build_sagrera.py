#!/usr/bin/env python3
"""Build sagrera_history.json — every historical data point we can find for
La Sagrera (Codi_Barri 27, district 9 Sant Andreu) plus contextual proxies.

Series produced (each tagged with its source):
  asking_eur_m2_actual    — Open Data BCN habitatges-2na-ma (annual, 2009-2015)
  asking_eur_m2_derived   — h2mave-totalt1b index × 2010 anchor → 2007-2011 absolute
  asking_eur_m2_semestral — h2mave-semestralt1b index × 2010 anchor → semestral 2007-2012
  transacted_eur_m2       — existing datasets.json transacted (quarterly 2019-2025)
  cadastral_eur_m2        — existing cadastral (annual 2018-2026)
  transactions_count      — existing notarial counts (annual 2012-2026)
  m2_residencial          — notaris_compravendes_trans_tip_us_sup (m² residencial transferits, annual)
  tinsa_district_eur_m2   — Tinsa IMIE Sant Andreu (quarterly 2001-2026, district proxy)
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
RAW = os.path.join(ROOT, "raw_data")
TINSA_DIR = os.path.join(ROOT, "raw_snapshots", "tinsa")
os.makedirs(RAW, exist_ok=True)

API = "https://opendata-ajuntament.barcelona.cat/data/api/3/action/package_show?id={}"
SAGRERA_CODE = "61"
SAGRERA_DISTRICT = "9"
ANCHOR_YEAR = 2010
ANCHOR_VALUE = 3227.0  # €/m² La Sagrera 2010 from habitatges-2na-ma (verified)


def http_get(url, cache=None):
    if cache:
        p = os.path.join(RAW, cache)
        if os.path.exists(p) and os.path.getsize(p) > 200:
            return open(p, "rb").read()
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    if cache:
        with open(os.path.join(RAW, cache), "wb") as f:
            f.write(data)
    return data


def fetch_resources(dataset_id):
    return json.loads(http_get(API.format(dataset_id)).decode())["result"]["resources"]


def parse_csv(raw):
    return list(csv.reader(io.StringIO(raw.decode("utf-8-sig", errors="replace"))))


# ------- 1) load existing datasets.json (already-built indicators) ----------
def load_existing():
    with open(os.path.join(ROOT, "datasets.json"), encoding="utf-8") as f:
        d = json.load(f)
    out = {}
    for ind, v in d["indicators"].items():
        series = []
        for p in v["periods"]:
            cell = v["data"].get(p, {}).get(SAGRERA_CODE)
            if cell:
                series.append({"period": p, "value": cell["price"], "source": cell.get("source", "actual")})
        if series:
            out[ind] = series
    return out


# ------- 2) h2mave-totalt1b annual indices (Base 2008=100), 2007-2011 -------
def fetch_h2mave_totalt1b():
    """Returns {year: index_value} for La Sagrera"""
    res = fetch_resources("h2mave-totalt1b")[0]
    rows = parse_csv(http_get(res["url"], cache="h2mave_totalt1b.csv"))
    header = rows[0]
    # Header: Dte., Barris, 2011, 2010, 2009, 2008, 2007, , ,
    out = {}
    for row in rows[1:]:
        if len(row) < 7:
            continue
        m = re.match(r"\s*(\d+)\s*[.\-]\s*(.+)", row[1])
        if not m or m.group(2).strip().lower() != "la sagrera":
            continue
        for col, year in zip(row[2:7], header[2:7]):
            try:
                out[int(year)] = float(col.replace(",", "."))
            except (ValueError, TypeError):
                pass
        break
    return out


# ------- 3) h2mave-semestralt1b semestral indices (Base 2008=100) -----------
def fetch_h2mave_semestralt1b():
    """Returns {(year, semester): index_value} for La Sagrera. Semesters labeled 1S/2S."""
    res = fetch_resources("h2mave-semestralt1b")[0]
    rows = parse_csv(http_get(res["url"], cache="h2mave_semestralt1b.csv"))
    if len(rows) < 2:
        return {}
    header = rows[0]
    # Multi-column per year (1S/2S). Detect year columns.
    # Pattern from sample: ,,2012,,2011,,,2010,,,2009,,,2008,,,2007,,
    # Build a list of (col_idx, year, semester) by counting non-empty year cells.
    year_cols = []
    cur_year = None
    for i, h in enumerate(header):
        h = (h or "").strip()
        m = re.fullmatch(r"20\d{2}", h)
        if m:
            cur_year = int(h)
            year_cols.append((i, cur_year, 1))
        elif cur_year is not None and i > 0 and not h:
            # Use empty cells immediately following a year header as 2S
            # Heuristic: if previous tuple's year is set and last semester was 1, this is 2S
            if year_cols and year_cols[-1][1] == cur_year and year_cols[-1][2] == 1:
                year_cols.append((i, cur_year, 2))
                cur_year = None  # done with this year
    out = {}
    for row in rows[1:]:
        if len(row) < 3:
            continue
        m = re.match(r"\s*(\d+)\s*[.\-]\s*(.+)", row[1])
        if not m or m.group(2).strip().lower() != "la sagrera":
            continue
        for col_idx, year, sem in year_cols:
            if col_idx >= len(row):
                continue
            v = (row[col_idx] or "").strip()
            try:
                out[(year, sem)] = float(v.replace(",", "."))
            except ValueError:
                pass
        break
    return out


# ------- 4) m² residencial transferits (annual sum) -------------------------
def fetch_m2_residential():
    res = fetch_resources("notaris_compravendes_trans_tip_us_sup")
    out = {}
    for r in res:
        m = re.search(r"(20\d{2})", r.get("name", ""))
        if not m:
            continue
        year = int(m.group(1))
        try:
            raw = http_get(r["url"], cache=f"not_sup_{year}.csv")
        except Exception as e:
            print(f"  m2 {year}: SKIP ({e})", file=sys.stderr)
            continue
        rows = parse_csv(raw)
        if not rows:
            continue
        header = [h.strip().strip('"') for h in rows[0]]
        try:
            i_b = header.index("Codi_Barri")
            i_u = header.index("Tipologia_Us_Desc")
            i_s = header.index("Superficie_m2")
        except ValueError:
            continue
        total = 0
        for row in rows[1:]:
            if len(row) <= max(i_b, i_u, i_s):
                continue
            if str(int(row[i_b])).zfill(2) != SAGRERA_CODE.zfill(2) and row[i_b] != SAGRERA_CODE.lstrip("0"):
                continue
            if "Residencial" not in row[i_u]:
                continue
            try:
                total += int(row[i_s])
            except ValueError:
                pass
        if total > 0:
            out[year] = total
    return out


# ------- 5) Tinsa Sant Andreu (quarterly €/m² appraised, district proxy) ----
def fetch_tinsa_sant_andreu():
    path = os.path.join(TINSA_DIR, "sant-andreu.html")
    if not os.path.exists(path):
        return []
    h = open(path, encoding="utf-8").read()
    arrs = re.findall(r"data:\s*\[([0-9.,\- ]{50,5000})\]", h)
    labs = re.findall(r"categories:\s*\[([^\]]{50,5000})\]", h)
    if not arrs or not labs:
        return []
    nums = [float(x) for x in re.findall(r"[0-9.\-]+", arrs[0])]
    labels = [s.strip().strip("'\"") for s in re.split(r"',\s*'|\",\s*\"", labs[0])]
    if labels:
        labels[0] = labels[0].lstrip("'\"")
        labels[-1] = labels[-1].rstrip("'\"")
    series = []
    for lbl, val in zip(labels, nums):
        m = re.match(r"(\d{4})\s+(\d)T", lbl)
        if not m:
            continue
        period = f"{m.group(1)}-Q{m.group(2)}"
        series.append({"period": period, "value": round(val, 1), "source": "actual"})
    return series


# ------- 6) Idealista press-room "histórico" (district monthly €/m² asking) --
IDEALISTA_DIR = os.path.join(ROOT, "raw_snapshots", "idealista_v2")


def parse_idealista_district(slug):
    """Return list of (yyyy-mm-01, eur_m2) sorted ascending."""
    path = os.path.join(IDEALISTA_DIR, f"{slug}.html")
    if not os.path.exists(path):
        return []
    h = open(path, encoding="utf-8").read()
    rows = re.findall(
        r'data-sortable="(20\d{2}-\d{2}-01)"[^>]*>[^<]+</td>\s*'
        r'<td data-sortable="([0-9.]+)"',
        h)
    out = sorted({d: float(v) for d, v in rows}.items())
    return out


def main():
    print("Loading existing datasets.json…", file=sys.stderr)
    existing = load_existing()

    print("Fetching h2mave-totalt1b (annual indices)…", file=sys.stderr)
    annual_idx = fetch_h2mave_totalt1b()
    # 2010 anchor: derived value = (anchor / idx_2010) * idx_year
    derived_annual = []
    if ANCHOR_YEAR in annual_idx and annual_idx[ANCHOR_YEAR]:
        ratio = ANCHOR_VALUE / annual_idx[ANCHOR_YEAR]
        for year in sorted(annual_idx):
            derived_annual.append({
                "period": str(year),
                "value": round(annual_idx[year] * ratio, 1),
                "index_value": annual_idx[year],
                "source": "actual" if year in (2010, 2011) else "derived"
            })

    print("Fetching h2mave-semestralt1b (semestral indices)…", file=sys.stderr)
    semestral_idx = fetch_h2mave_semestralt1b()
    derived_semestral = []
    # Anchor: nearest semester to 2010 — use 2010-1S if present
    anchor_key = (2010, 1) if (2010, 1) in semestral_idx else \
        (max((y, s) for (y, s) in semestral_idx if y == 2010), ) if any(y == 2010 for (y, s) in semestral_idx) else None
    if isinstance(anchor_key, tuple) and anchor_key in semestral_idx:
        anchor_idx = semestral_idx[anchor_key]
        # anchor approx (2010 annual avg = 4310, assume ~equal across both semesters)
        if anchor_idx:
            ratio = ANCHOR_VALUE / anchor_idx
            for (year, sem) in sorted(semestral_idx):
                v = semestral_idx[(year, sem)]
                derived_semestral.append({
                    "period": f"{year}-S{sem}",
                    "value": round(v * ratio, 1),
                    "index_value": v,
                    "source": "derived" if year != 2010 else "actual"
                })

    print("Fetching notaris_..._sup (m² residencial)…", file=sys.stderr)
    m2res = fetch_m2_residential()
    m2_series = [
        {"period": str(y), "value": v, "source": "actual"}
        for y, v in sorted(m2res.items())
    ]

    print("Reading Tinsa Sant Andreu (district proxy)…", file=sys.stderr)
    tinsa = fetch_tinsa_sant_andreu()

    print("Reading Idealista Sant Andreu monthly historic…", file=sys.stderr)
    idealista_sa = parse_idealista_district("sant-andreu")
    # Compute Sagrera/Sant-Andreu calibration ratio from 2009-2015 OD BCN actuals
    asking_actual = existing.get("asking", [])
    sagrera_by_year = {int(r["period"]): r["value"] for r in asking_actual if r.get("value")}
    sa_yearly = {}
    for d, v in idealista_sa:
        y = int(d[:4])
        sa_yearly.setdefault(y, []).append(v)
    sa_yearly = {y: sum(vs) / len(vs) for y, vs in sa_yearly.items()}
    overlap_years = sorted(set(sagrera_by_year) & set(sa_yearly))
    if overlap_years:
        ratios = [sagrera_by_year[y] / sa_yearly[y] for y in overlap_years]
        sagrera_ratio = sum(ratios) / len(ratios)
    else:
        sagrera_ratio = 1.0
    idealista_proxy = [
        {"period": d, "value": round(v * sagrera_ratio, 2),
         "district_value": v,
         "source": "actual" if int(d[:4]) in sagrera_by_year else "derived"}
        for d, v in idealista_sa
    ]

    payload = {
        "neighborhood": {
            "code": SAGRERA_CODE,
            "name": "la Sagrera",
            "district": "Sant Andreu",
            "district_code": SAGRERA_DISTRICT,
        },
        "anchor": {"year": ANCHOR_YEAR, "value_eur_m2": ANCHOR_VALUE,
                   "source": "Open Data BCN habitatges-2na-ma (2010 asking)"},
        "series": {
            "asking_actual": {
                "label": "Asking price €/m² — actual (Open Data BCN, Idealista)",
                "unit": "€/m²",
                "granularity": "annual",
                "source_id": "opendatabcn_2na_ma",
                "data": existing.get("asking", []),
            },
            "asking_derived_annual": {
                "label": "Asking price €/m² — derived from 2008-base index",
                "unit": "€/m²",
                "granularity": "annual",
                "source_id": "opendatabcn_h2mave_totalt1b",
                "method": f"value = anchor({ANCHOR_VALUE}€/m² @ {ANCHOR_YEAR}) × (year_index / {ANCHOR_YEAR}_index)",
                "data": derived_annual,
            },
            "asking_derived_semestral": {
                "label": "Asking price €/m² — derived semestral (h2mave-semestralt1b)",
                "unit": "€/m²",
                "granularity": "semestral",
                "source_id": "opendatabcn_h2mave_semestralt1b",
                "method": f"value = anchor({ANCHOR_VALUE}€/m² @ 2010-1S) × (period_index / 2010-1S_index)",
                "data": derived_semestral,
            },
            "transacted": {
                "label": "Transacted price €/m² (notarial, OpenDataBCN/GitHub)",
                "unit": "€/m²",
                "granularity": "quarterly",
                "source_id": "opendatabcn_compravenda",
                "data": existing.get("transacted", []),
            },
            "cadastral": {
                "label": "Cadastral unit value €/m²",
                "unit": "€/m²",
                "granularity": "annual",
                "source_id": "opendatabcn_cadastre_valor",
                "data": existing.get("cadastral", []),
            },
            "transactions_count": {
                "label": "Residential sales count (notarial)",
                "unit": "transactions",
                "granularity": "annual",
                "source_id": "opendatabcn_notaris",
                "data": existing.get("transactions", []),
            },
            "m2_residencial": {
                "label": "Residential m² transferred (notarial)",
                "unit": "m²",
                "granularity": "annual",
                "source_id": "opendatabcn_notaris_sup",
                "data": m2_series,
            },
            "tinsa_sant_andreu": {
                "label": "Tinsa IMIE — Sant Andreu district (€/m² appraised, proxy)",
                "unit": "€/m²",
                "granularity": "quarterly",
                "source_id": "tinsa_imie",
                "note": "District-level (not barri-level). Proxy for La Sagrera trend.",
                "data": tinsa,
            },
            "idealista_sa_monthly": {
                "label": "Asking €/m² — Sant Andreu Idealista monthly × Sagrera/SA ratio",
                "unit": "€/m²",
                "granularity": "monthly",
                "source_id": "idealista_press_historico",
                "note": (f"Sant Andreu district series scaled by ratio "
                         f"{sagrera_ratio:.4f} (mean of Sagrera/SA over "
                         f"{overlap_years[0]}-{overlap_years[-1]} OD BCN actuals)."),
                "calibration": {
                    "ratio": round(sagrera_ratio, 4),
                    "overlap_years": overlap_years,
                },
                "data": idealista_proxy,
            },
        },
        "sources": [
            {"id": "opendatabcn_2na_ma",
             "title": "Open Data BCN — habitatges-2na-ma",
             "url": "https://opendata-ajuntament.barcelona.cat/data/en/dataset/habitatges-2na-ma",
             "license": "CC-BY 4.0", "publisher": "Ajuntament de Barcelona / Idealista"},
            {"id": "opendatabcn_h2mave_totalt1b",
             "title": "Open Data BCN — h2mave-totalt1b (annual index 2008=100, 2007-2011)",
             "url": "https://opendata-ajuntament.barcelona.cat/data/en/dataset/h2mave-totalt1b",
             "license": "CC-BY 4.0", "publisher": "Ajuntament de Barcelona"},
            {"id": "opendatabcn_h2mave_semestralt1b",
             "title": "Open Data BCN — h2mave-semestralt1b (semestral index 2008=100, 2007-2012)",
             "url": "https://opendata-ajuntament.barcelona.cat/data/en/dataset/h2mave-semestralt1b",
             "license": "CC-BY 4.0", "publisher": "Ajuntament de Barcelona"},
            {"id": "opendatabcn_compravenda",
             "title": "Open Data BCN — Real-estate sale prices (via lucaabdu/housepricesbcn)",
             "url": "https://opendata-ajuntament.barcelona.cat/data/en/dataset/est-mercat-immobiliari-compravenda-preu-mitja-trimestral",
             "license": "CC-BY 4.0", "publisher": "Ajuntament de Barcelona"},
            {"id": "opendatabcn_cadastre_valor",
             "title": "Open Data BCN — Cadastral values of housing premises",
             "url": "https://opendata-ajuntament.barcelona.cat/data/en/dataset/est-cadastre-habitatges-valor-cadastral",
             "license": "CC-BY 4.0", "publisher": "Ajuntament de Barcelona / Catastro"},
            {"id": "opendatabcn_notaris",
             "title": "Open Data BCN — Notarial transactions (count)",
             "url": "https://opendata-ajuntament.barcelona.cat/data/en/dataset/notaris_compravendes_trans_tip_us",
             "license": "CC-BY 4.0", "publisher": "Ajuntament de Barcelona"},
            {"id": "opendatabcn_notaris_sup",
             "title": "Open Data BCN — Notarial transactions (m² transferred)",
             "url": "https://opendata-ajuntament.barcelona.cat/data/en/dataset/notaris_compravendes_trans_tip_us_sup",
             "license": "CC-BY 4.0", "publisher": "Ajuntament de Barcelona"},
            {"id": "tinsa_imie",
             "title": "Tinsa IMIE — Precio vivienda (Sant Andreu)",
             "url": "https://www.tinsa.es/precio-vivienda/catalunya/barcelona/barcelona/sant-andreu/",
             "license": "Tinsa terms (citation only)", "publisher": "Tinsa S.A."},
            {"id": "idealista_press_historico",
             "title": "Idealista — Sala de prensa, evolución histórica de precios (Sant Andreu)",
             "url": "https://www.idealista.com/sala-de-prensa/informes-precio-vivienda/venta/cataluna/barcelona-provincia/barcelona/sant-andreu/historico/",
             "license": "Idealista terms (educational/non-commercial citation)",
             "publisher": "Idealista S.A.",
             "note": "One-off scrape via Wayback Machine. District-level only; calibrated to La Sagrera via overlap ratio."},
        ],
    }

    out_path = os.path.join(ROOT, "sagrera_history.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)

    print(f"\nWrote {out_path}", file=sys.stderr)
    for k, v in payload["series"].items():
        n = len(v["data"])
        if n:
            first = v["data"][0]; last = v["data"][-1]
            print(f"  {k:30s} {n:3d} pts: {first['period']} → {last['period']}", file=sys.stderr)
        else:
            print(f"  {k:30s} 0 pts", file=sys.stderr)


if __name__ == "__main__":
    main()
