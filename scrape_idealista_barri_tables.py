"""Scrape Idealista press-room district pages to get per-barri current prices.

URL pattern (no /historico/):
  https://www.idealista.com/sala-de-prensa/informes-precio-vivienda/venta/cataluna/barcelona-provincia/barcelona/<district-slug>/

Direct fetch returns 403 → use Wayback Machine.

The page contains a per-barri table with columns: name, price €/m², monthly%, quarterly%,
annual%, máximo histórico (price + month/year), variación vs máximo.

Output: raw_data/idealista_barri_table.json keyed by district slug.
"""
from __future__ import annotations
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW_DIR = ROOT / "raw_snapshots" / "idealista_barri_tables"
RAW_DIR.mkdir(parents=True, exist_ok=True)
OUT = ROOT / "raw_data" / "idealista_barri_table.json"

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"

DISTRICTS = {
    "01": "ciutat-vella",
    "02": "eixample",
    "03": "sants-montjuic",
    "04": "les-corts",
    "05": "sarria-sant-gervasi",
    "06": "gracia",
    "07": "horta-guinardo",
    "08": "nou-barris",
    "09": "sant-andreu",
    "10": "sant-marti",
}

MONTHS = {"ene":"01","feb":"02","mar":"03","abr":"04","may":"05","mayo":"05",
          "jun":"06","jul":"07","ago":"08","sep":"09","sept":"09",
          "oct":"10","nov":"11","dic":"12"}


def fetch_wayback(url: str) -> str:
    wb = "https://web.archive.org/web/2026/" + url
    req = urllib.request.Request(wb, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=45) as r:
        return r.read().decode("utf-8", "replace")


def parse_pct(s: str) -> float | None:
    s = s.strip().replace(" ", "").replace(",", ".")
    s = s.replace("&nbsp;", "").replace("\u00a0", "")
    m = re.match(r"([+\-]?\d+\.?\d*)%", s)
    return float(m.group(1)) if m else None


def parse_price(s: str) -> int | None:
    m = re.search(r"([\d.]+)\s*€/m2", s)
    if not m:
        return None
    return int(m.group(1).replace(".", ""))


def parse_max_hist(s: str) -> tuple[int | None, str | None]:
    # "5.062 €/m2 abr 2026"
    m = re.match(r"([\d.]+)\s*€/m2\s+([a-záéíóúñ.]+)\s+(\d{4})", s.strip().lower())
    if not m:
        return None, None
    price = int(m.group(1).replace(".", ""))
    month_token = m.group(2).rstrip(".")
    mm = MONTHS.get(month_token)
    if not mm:
        return price, None
    return price, f"{m.group(3)}-{mm}-01"


# Reproduces ROW_RE: captures all <tr>…</tr> first, then split inner tds.
ROW_RE = re.compile(r"<tr[^>]*>(.*?)</tr>", re.DOTALL)
TD_RE = re.compile(r"<td[^>]*>(.*?)</td>", re.DOTALL)


def parse_table(html: str) -> list[dict]:
    rows = []
    for r in ROW_RE.findall(html):
        tds = TD_RE.findall(r)
        if len(tds) < 7:
            continue
        cells = [re.sub(r"<[^>]+>", "", t).strip() for t in tds]
        cells = [c.replace("&nbsp;", " ").replace("&#039;", "'") for c in cells]
        name = cells[0].strip()
        if not name or "€/m2" in name:
            continue
        price = parse_price(cells[1])
        if not price:
            continue
        rows.append({
            "name": name,
            "price": price,
            "var_monthly_pct": parse_pct(cells[2]),
            "var_quarterly_pct": parse_pct(cells[3]),
            "var_annual_pct": parse_pct(cells[4]),
            "max_hist_price": parse_max_hist(cells[5])[0],
            "max_hist_date": parse_max_hist(cells[5])[1],
            "var_vs_max_pct": parse_pct(cells[6]),
        })
    return rows


def find_district_summary(html: str) -> dict | None:
    """Try to find the district-level row (the first row with district name or summary)."""
    # Strategy: scan rows, pick the one whose name matches the district title text in the page.
    # Title example: "Sant Martí" appears as h1 / strong before the table.
    m = re.search(r'<h1[^>]*>([^<]+)</h1>', html)
    title = m.group(1).strip() if m else ""
    rows = parse_table(html)
    if not rows:
        return None
    # The summary row tends to be first (in screenshot it's "Sant Martí" with avg).
    # We'll just return the first row regardless.
    summary = rows[0]
    summary["_inferred_title"] = title
    return summary


def main() -> None:
    out: dict[str, dict] = {}
    for code, slug in DISTRICTS.items():
        url = f"https://www.idealista.com/sala-de-prensa/informes-precio-vivienda/venta/cataluna/barcelona-provincia/barcelona/{slug}/"
        cache = RAW_DIR / f"{slug}.html"
        if cache.exists():
            html = cache.read_text()
            print(f"  cache  {slug}")
        else:
            try:
                print(f"  fetch  {slug} ...", end=" ", flush=True)
                html = fetch_wayback(url)
                cache.write_text(html)
                print(f"OK ({len(html)//1024} KB)")
            except Exception as e:
                print(f"FAIL {e}")
                continue
            time.sleep(1.0)

        rows = parse_table(html)
        # First row = district summary; rest = barris.
        district_row = rows[0] if rows else None
        barris = rows[1:] if len(rows) > 1 else []
        out[slug] = {
            "district_code": code,
            "district_slug": slug,
            "district_summary": district_row,
            "barris": barris,
            "snapshot_date": district_row.get("max_hist_date") if district_row else None,
        }
        print(f"     district={district_row['name'] if district_row else '?'} "
              f"price={district_row['price'] if district_row else '?'} barris={len(barris)}")

    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2))
    print(f"\nWrote {OUT}")


if __name__ == "__main__":
    main()
