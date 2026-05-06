"""Parse the live Playwright dump in raw_snapshots/idealista_live_2026_05/all_districts.json
into raw_data/idealista_barri_table.json (current schema), keyed by district slug.

Each district has:
  - district_summary: { price, var_monthly_pct, var_quarterly_pct, var_annual_pct,
                        max_hist_price, max_hist_date, var_vs_max_pct }
  - barris: [{ name, price, var_monthly_pct, var_quarterly_pct, var_annual_pct,
              max_hist_price, max_hist_date, var_vs_max_pct }]
  - district_monthly: [{ period, price, var_monthly_pct, var_quarterly_pct, var_annual_pct }]
"""
import json, os, re, sys
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "raw_snapshots", "idealista_live_2026_05", "all_districts.json")

ES_MONTHS = {
    'enero':'01','febrero':'02','marzo':'03','abril':'04','mayo':'05','junio':'06',
    'julio':'07','agosto':'08','septiembre':'09','octubre':'10','noviembre':'11','diciembre':'12',
    'ene':'01','feb':'02','mar':'03','abr':'04','may':'05','jun':'06',
    'jul':'07','ago':'08','sep':'09','oct':'10','nov':'11','dic':'12',
}


def parse_price(s):
    if not s: return None
    m = re.search(r"([\d.]+)\s*€", s)
    if not m: return None
    return float(m.group(1).replace('.', ''))


def parse_pct(s):
    if not s: return None
    s = s.replace(' ', '').replace(',', '.')
    m = re.search(r"([+-])?\s*([\d.]+)\s*%", s)
    if not m: return None
    sign = -1 if m.group(1) == '-' else 1
    return sign * float(m.group(2))


def parse_max_hist(cell):
    """e.g. '8.908 €/m2 mar 2026' → (8908.0, '2026-03-01')"""
    if not cell: return (None, None)
    price = parse_price(cell)
    m = re.search(r"([a-záéíóú]{3,})\s+(20\d{2})", cell.lower())
    if m and m.group(1) in ES_MONTHS:
        return (price, f"{m.group(2)}-{ES_MONTHS[m.group(1)]}-01")
    return (price, None)


def parse_period(s):
    m = re.search(r"([A-Za-záéíóú]+)\s+(20\d{2})", s)
    if not m: return None
    mo = m.group(1).lower()
    return f"{m.group(2)}-{ES_MONTHS.get(mo, '00')}-01" if mo in ES_MONTHS else None


def main():
    src = json.load(open(SRC))
    out = {}
    for slug, info in src.items():
        tables = info["tables"]
        # Table 0 = per-barri table (header + summary + N barris)
        # Table 1 = monthly history of district
        per_barri_tbl = tables[0]
        header = per_barri_tbl[0]
        rows = per_barri_tbl[1:]
        summary_row = rows[0]
        max_price, max_date = parse_max_hist(summary_row[5])
        district_summary = {
            "name": summary_row[0],
            "price": parse_price(summary_row[1]),
            "var_monthly_pct": parse_pct(summary_row[2]),
            "var_quarterly_pct": parse_pct(summary_row[3]),
            "var_annual_pct": parse_pct(summary_row[4]),
            "max_hist_price": max_price,
            "max_hist_date": max_date,
            "var_vs_max_pct": parse_pct(summary_row[6]),
        }
        # Period encoded in column header "Precio m2 abr 2026" → 2026-04-01
        ref_period = None
        m = re.search(r"([a-záéíóú]+)\s+(20\d{2})", header[1].lower())
        if m and m.group(1) in ES_MONTHS:
            ref_period = f"{m.group(2)}-{ES_MONTHS[m.group(1)]}-01"
        district_summary["ref_period"] = ref_period

        barris = []
        for r in rows[1:]:
            mp, md = parse_max_hist(r[5])
            barris.append({
                "name": r[0],
                "price": parse_price(r[1]),
                "var_monthly_pct": parse_pct(r[2]),
                "var_quarterly_pct": parse_pct(r[3]),
                "var_annual_pct": parse_pct(r[4]),
                "max_hist_price": mp,
                "max_hist_date": md,
                "var_vs_max_pct": parse_pct(r[6]),
            })

        district_monthly = []
        if len(tables) > 1:
            for r in tables[1][1:]:
                period = parse_period(r[0])
                if not period: continue
                district_monthly.append({
                    "period": period,
                    "price": parse_price(r[1]),
                    "var_monthly_pct": parse_pct(r[2]),
                    "var_quarterly_pct": parse_pct(r[3]),
                    "var_annual_pct": parse_pct(r[4]),
                })

        out[slug] = {
            "source_url": f"https://www.idealista.com/sala-de-prensa/informes-precio-vivienda/venta/cataluna/barcelona-provincia/barcelona/{slug}/",
            "captured_at": "2026-05-06",
            "ref_period": ref_period,
            "district_summary": district_summary,
            "barris": barris,
            "district_monthly_recent": district_monthly,
        }

    out_path = os.path.join(ROOT, "raw_data", "idealista_barri_table.json")
    json.dump(out, open(out_path, "w"), indent=2, ensure_ascii=False)
    total_barris = sum(len(d["barris"]) for d in out.values())
    print(f"wrote {out_path}: {len(out)} districts, {total_barris} barri rows", file=sys.stderr)


if __name__ == "__main__":
    main()
