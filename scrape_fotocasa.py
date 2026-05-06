"""Scraper for Fotocasa "Indice de precio de vivienda" per barri/district.

Source URL pattern (public, no auth):
  https://www.fotocasa.es/indice-precio-vivienda/barcelona-capital/<slug>

Inside the HTML, four JS variables hold base64-encoded JSON arrays:
  ysd : annual sale price (€/m²)        ~5-6 yearly points
  msd : monthly sale price (€/m²)       last 13 months (rolling)
  yrd : annual rent price (€/month)     ~3-4 yearly points
  mrd : monthly rent price (€/month)    last 13 months (rolling)

Each item: {"Label": "2024" | "abril de 2025", "Value": <int>}.

We try barri-level slugs first; if none match, we fall back to the district
slug (less granular). The output records `level` ('barri' | 'district') so the
UI can show which cells are not 100% barri-accurate.
"""
from __future__ import annotations

import base64
import json
import re
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GEOJSON = ROOT / "barris.geojson"
RAW_DIR = ROOT / "raw_snapshots" / "fotocasa"
OUT_FILE = ROOT / "raw_data" / "fotocasa_barri_history.json"
RAW_DIR.mkdir(parents=True, exist_ok=True)
OUT_FILE.parent.mkdir(parents=True, exist_ok=True)

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
BASE = "https://www.fotocasa.es/indice-precio-vivienda/barcelona-capital/"
SLEEP = 1.0  # be polite

DISTRICT_SLUG = {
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

MONTH_ES = {
    "enero": "01", "febrero": "02", "marzo": "03", "abril": "04",
    "mayo": "05", "junio": "06", "julio": "07", "agosto": "08",
    "septiembre": "09", "octubre": "10", "noviembre": "11", "diciembre": "12",
}

# Catalan→Fotocasa slug overrides (only used when title-verification is needed).
SLUG_OVERRIDES: dict[str, str] = {
    "el Barri Gòtic": "barri-gotic",
    "Verdun": "verdum",  # Fotocasa typo: "verdum" not "verdun"
    "la Trinitat Vella": "trinitat-vella",  # without article
}


def slugify(s: str, keep_apostrophe_dash: bool = True) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = s.lower()
    if keep_apostrophe_dash:
        s = re.sub(r"[\u2019']", "-", s)
    else:
        s = re.sub(r"[\u2019']", "", s)
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


def candidate_slugs(name: str) -> list[str]:
    if name in SLUG_OVERRIDES:
        return [SLUG_OVERRIDES[name]]
    cands: list[str] = []
    # 1) preserve articles, apostrophe -> dash
    cands.append(slugify(name, keep_apostrophe_dash=True))
    # 2) preserve articles, apostrophe stripped (e.g., "leixample")
    cands.append(slugify(name, keep_apostrophe_dash=False))
    # 3) without leading article
    base = cands[0]
    for art in ("el-", "la-", "l-", "les-", "els-"):
        if base.startswith(art):
            cands.append(base[len(art):])
            break
    return list(dict.fromkeys(cands))


TITLE_RE = re.compile(r"<title>([^<]+)</title>")
NAME_IN_TITLE_RE = re.compile(r"Precio viviendas\s+(.+?),\s+Barcelona", re.IGNORECASE)


def page_neighbourhood(html: str) -> str | None:
    """Extract the neighbourhood/district name from the title.
    Returns None if the page is the city-wide fallback ("Precio viviendas  Barcelona ...").
    """
    m = TITLE_RE.search(html)
    if not m:
        return None
    nm = NAME_IN_TITLE_RE.search(m.group(1))
    if not nm:
        return None
    label = nm.group(1).strip()
    return label or None


def fetch(url: str) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception:
        return 0, ""


VAR_RE = re.compile(r'var\s+(ysd|msd|yrd|mrd)\s*=\s*"([A-Za-z0-9+/=]+)"')


def extract_vars(html: str) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for m in VAR_RE.finditer(html):
        var, b64 = m.group(1), m.group(2)
        try:
            decoded = base64.b64decode(b64).decode("utf-8")
            out[var] = json.loads(decoded)
        except Exception:
            pass
    return out


def label_to_period(label: str, kind: str) -> str | None:
    """kind = 'year' (returns 'YYYY-12-31') or 'month' (returns 'YYYY-MM-01')."""
    if kind == "year":
        if re.fullmatch(r"\d{4}", label):
            return f"{label}-12-31"
        return None
    # month -> "abril de 2025"
    m = re.match(r"([a-záéíóú]+)\s+de\s+(\d{4})", label.lower())
    if not m:
        return None
    month = MONTH_ES.get(m.group(1))
    if not month:
        return None
    return f"{m.group(2)}-{month}-01"


def normalise(data: dict[str, list[dict]]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {"ysd": [], "msd": [], "yrd": [], "mrd": []}
    for var, kind in (("ysd", "year"), ("msd", "month"), ("yrd", "year"), ("mrd", "month")):
        for it in data.get(var, []):
            p = label_to_period(it.get("Label", ""), kind)
            v = it.get("Value")
            if p and isinstance(v, (int, float)) and v > 0:
                out[var].append({"period": p, "value": float(v)})
    return out


def try_barri(name: str) -> tuple[str | None, str, dict | None, str | None]:
    """Returns (slug, level, normalised_data, page_label)."""
    for slug in candidate_slugs(name):
        cached = RAW_DIR / f"{slug}.html"
        if cached.exists():
            html = cached.read_text()
            status = 200
        else:
            url = BASE + slug
            status, html = fetch(url)
            time.sleep(SLEEP)
        if status != 200 or "var ysd" not in html:
            continue
        label = page_neighbourhood(html)
        if not label:
            # city-wide fallback page (slug not recognised)
            continue
        cached.write_text(html)
        data = normalise(extract_vars(html))
        if any(data.values()):
            return slug, "barri", data, label
    return None, "miss", None, None


def try_district(district_code: str) -> tuple[str | None, dict | None, str | None]:
    slug = DISTRICT_SLUG.get(district_code)
    if not slug:
        return None, None, None
    cached = RAW_DIR / f"district-{slug}.html"
    if cached.exists():
        html = cached.read_text()
    else:
        url = BASE + slug
        status, html = fetch(url)
        time.sleep(SLEEP)
        if status != 200:
            return None, None, None
        cached.write_text(html)
    label = page_neighbourhood(html)
    if not label:
        return None, None, None
    data = normalise(extract_vars(html))
    if any(data.values()):
        return slug, data, label
    return None, None, None


def main() -> None:
    geo = json.loads(GEOJSON.read_text())
    out: dict[str, dict] = {}
    district_cache: dict[str, tuple[str | None, dict | None, str | None]] = {}

    barris = [(f["properties"]["BARRI"], f["properties"]["NOM"], f["properties"]["DISTRICTE"])
              for f in geo["features"]]
    barris.sort(key=lambda x: x[0])

    for code, name, distr in barris:
        slug, level, data, label = try_barri(name)
        if not data:
            if distr not in district_cache:
                district_cache[distr] = try_district(distr)
            d_slug, d_data, d_label = district_cache[distr]
            if d_data:
                slug, level, data, label = d_slug, "district", d_data, d_label
        if data:
            out[code] = {
                "code": code,
                "name": name,
                "districte": distr,
                "fotocasa_slug": slug,
                "fotocasa_label": label,
                "level": level,
                "data": data,
            }
            print(f"  ✓ {code} {name:42s} → {slug:38s} [{level:8s}] label='{label}'  ysd={len(data['ysd'])} msd={len(data['msd'])}")
        else:
            out[code] = {
                "code": code, "name": name, "districte": distr,
                "fotocasa_slug": None, "fotocasa_label": None, "level": "miss",
                "data": {"ysd": [], "msd": [], "yrd": [], "mrd": []},
            }
            print(f"  ✗ {code} {name:42s} (no data)")

    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=2))
    barri_hits = sum(1 for v in out.values() if v["level"] == "barri")
    distr_hits = sum(1 for v in out.values() if v["level"] == "district")
    miss = sum(1 for v in out.values() if v["level"] == "miss")
    print(f"\nTotal: {len(out)} barris  |  barri-level: {barri_hits}  district-proxy: {distr_hits}  miss: {miss}")
    print(f"Wrote {OUT_FILE}")


if __name__ == "__main__":
    main()
