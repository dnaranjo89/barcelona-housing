"""Use Playwright to fetch the LIVE per-barri tables from Idealista press-room.

For each of the 10 BCN districts, navigate to the page and read the per-barri
table that the screenshot showed. Output: raw_data/idealista_barri_table_live.json
"""
from __future__ import annotations
import json
import re
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "raw_snapshots" / "idealista_barri_live"
RAW.mkdir(parents=True, exist_ok=True)
OUT = ROOT / "raw_data" / "idealista_barri_table_live.json"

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


def parse_pct(s: str) -> float | None:
    if not s: return None
    s = s.replace(" ", "").replace(",", ".").replace("\u00a0", "")
    m = re.match(r"([+\-]?\d+\.?\d*)%", s)
    return float(m.group(1)) if m else None


def parse_price(s: str) -> int | None:
    if not s: return None
    m = re.search(r"([\d.]+)\s*€/m", s)
    return int(m.group(1).replace(".", "")) if m else None


def parse_max(s: str) -> tuple[int|None, str|None]:
    if not s: return None, None
    m = re.match(r"\s*([\d.]+)\s*€/m\d?\s+([a-záéíóúñ.]+)\s+(\d{4})", s.strip().lower())
    if not m: return parse_price(s), None
    price = int(m.group(1).replace(".", ""))
    mm = MONTHS.get(m.group(2).rstrip("."))
    return price, f"{m.group(3)}-{mm}-01" if mm else None


def main():
    out = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(
            user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="es-ES",
            viewport={"width": 1280, "height": 1600},
        )
        page = ctx.new_page()

        for code, slug in DISTRICTS.items():
            url = f"https://www.idealista.com/sala-de-prensa/informes-precio-vivienda/venta/cataluna/barcelona-provincia/barcelona/{slug}/"
            print(f"  [{slug}] ...", end=" ", flush=True)
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=45000)
                # Cookie banner / overlay — try to dismiss
                for sel in ['button#didomi-notice-agree-button', 'button:has-text("Aceptar")']:
                    try:
                        page.locator(sel).first.click(timeout=2500)
                        break
                    except Exception:
                        pass
                page.wait_for_selector("table", timeout=20000)
                time.sleep(0.5)
                html = page.content()
                (RAW / f"{slug}.html").write_text(html)

                rows = page.locator("table tr").all()
                parsed = []
                for r in rows:
                    cells = [c.inner_text().strip() for c in r.locator("th,td").all()]
                    if len(cells) < 7: continue
                    name = cells[0].strip()
                    if not name or "€/m" in name: continue
                    price = parse_price(cells[1])
                    if not price: continue
                    mx_p, mx_d = parse_max(cells[5])
                    parsed.append({
                        "name": name,
                        "price": price,
                        "var_monthly_pct": parse_pct(cells[2]),
                        "var_quarterly_pct": parse_pct(cells[3]),
                        "var_annual_pct": parse_pct(cells[4]),
                        "max_hist_price": mx_p,
                        "max_hist_date": mx_d,
                        "var_vs_max_pct": parse_pct(cells[6]),
                    })
                summary = parsed[0] if parsed else None
                barris = parsed[1:] if len(parsed) > 1 else []
                out[slug] = {
                    "district_code": code,
                    "district_slug": slug,
                    "district_summary": summary,
                    "barris": barris,
                }
                print(f"OK  district={summary['name'] if summary else '?'} price={summary['price'] if summary else '?'} barris={len(barris)}")
            except Exception as e:
                print(f"FAIL {e}")
                out[slug] = {"district_code": code, "district_slug": slug, "error": str(e)}
            time.sleep(1.0)

        browser.close()

    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2))
    print(f"\nWrote {OUT}")


if __name__ == "__main__":
    main()
