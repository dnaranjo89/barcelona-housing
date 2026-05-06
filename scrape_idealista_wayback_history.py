"""Scrape ALL available Wayback snapshots of Idealista's per-district press-room
pages (the ones that contain the per-barri table).

For each of the 10 BCN districts:
  1. Query the CDX API for every successful capture of:
       idealista.com/sala-de-prensa/informes-precio-vivienda/venta/cataluna/barcelona-provincia/barcelona/<slug>/
  2. For each unique month-snapshot (collapse=timestamp:6), fetch the raw HTML
     using the `id_` rewriter flavour.
  3. Save HTML to raw_snapshots/idealista_wayback_history/<slug>/<YYYYMMDDHHMMSS>.html
  4. Parse table[0] (per-barri table) and dump all parsed snapshots into
     raw_data/idealista_wayback_history.json keyed as:
       { slug: { snapshot_ts: { ref_period, district_summary, barris: [...] } } }

Idempotent: skips HTML files already on disk.
"""
import json, os, re, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
DISTRICT_SLUGS = ['ciutat-vella','eixample','sants-montjuic','les-corts',
                  'sarria-sant-gervasi','gracia','horta-guinardo',
                  'nou-barris','sant-andreu','sant-marti']

BASE = "https://www.idealista.com/sala-de-prensa/informes-precio-vivienda/venta/cataluna/barcelona-provincia/barcelona"
OUT_DIR = os.path.join(ROOT, "raw_snapshots", "idealista_wayback_history")
PARSED_OUT = os.path.join(ROOT, "raw_data", "idealista_wayback_history.json")

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/126.0.0.0 Safari/537.36")


def http_get(url, retries=3):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA,
                "Accept-Encoding": "gzip, deflate",
            })
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
                enc = r.headers.get("Content-Encoding", "").lower()
                if enc == "gzip" or (data[:2] == b"\x1f\x8b"):
                    import gzip
                    data = gzip.decompress(data)
                elif enc == "deflate":
                    import zlib
                    data = zlib.decompress(data)
                return data
        except Exception as e:
            last = e
            time.sleep(2 + 3*i)
    raise last


def cdx_snapshots(slug):
    url = f"{BASE}/{slug}/"
    cdx = (f"http://web.archive.org/cdx/search/cdx?"
           f"url={urllib.parse.quote(url, safe='')}"
           f"&output=json&fl=timestamp,original,statuscode"
           f"&filter=statuscode:200"
           f"&collapse=digest")  # collapse exact-duplicate captures only
    raw = http_get(cdx).decode()
    rows = json.loads(raw)
    if not rows: return []
    rows = rows[1:]  # drop header
    return [(r[0], r[1]) for r in rows]


# ---------- parsing ----------
ES_MONTHS = {
    'enero':'01','febrero':'02','marzo':'03','abril':'04','mayo':'05','junio':'06',
    'julio':'07','agosto':'08','septiembre':'09','octubre':'10','noviembre':'11','diciembre':'12',
    'ene':'01','feb':'02','mar':'03','abr':'04','may':'05','jun':'06',
    'jul':'07','ago':'08','sep':'09','oct':'10','nov':'11','dic':'12',
}


def _strip_tags(s):
    return re.sub(r"<[^>]+>", " ", s).replace("&nbsp;", " ").replace("&euro;", "€").strip()


def _norm_ws(s):
    return re.sub(r"\s+", " ", s).strip()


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
    if not cell: return (None, None)
    price = parse_price(cell)
    m = re.search(r"([a-záéíóú]{3,})\s+(20\d{2})", cell.lower())
    if m and m.group(1) in ES_MONTHS:
        return (price, f"{m.group(2)}-{ES_MONTHS[m.group(1)]}-01")
    return (price, None)


def extract_first_table_rows(html):
    """Return list[ list[str] ] for the first <table> on the page."""
    m = re.search(r"<table[^>]*>(.*?)</table>", html, re.DOTALL | re.IGNORECASE)
    if not m: return []
    body = m.group(1)
    rows = []
    for tr in re.finditer(r"<tr[^>]*>(.*?)</tr>", body, re.DOTALL | re.IGNORECASE):
        cells = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr.group(1), re.DOTALL | re.IGNORECASE)
        rows.append([_norm_ws(_strip_tags(c)) for c in cells])
    return [r for r in rows if r]


def parse_html(html):
    rows = extract_first_table_rows(html)
    if not rows or len(rows) < 2:
        return None
    header = rows[0]
    # Detect ref_period from header column 1 ("Precio m2 abr 2026")
    ref_period = None
    if len(header) > 1:
        m = re.search(r"([a-záéíóú]+)\s+(20\d{2})", header[1].lower())
        if m and m.group(1) in ES_MONTHS:
            ref_period = f"{m.group(2)}-{ES_MONTHS[m.group(1)]}-01"

    # Older snapshots have a different column layout: "precio | variación mensual" only
    # We try to be permissive: row[0]=name, row[1]=price, row[2..]=variations, row[?]=max
    summary = rows[1]
    if len(summary) < 2: return None
    max_p, max_d = parse_max_hist(summary[5]) if len(summary) > 5 else (None, None)
    district_summary = {
        "name": summary[0],
        "price": parse_price(summary[1]),
        "var_monthly_pct":   parse_pct(summary[2]) if len(summary)>2 else None,
        "var_quarterly_pct": parse_pct(summary[3]) if len(summary)>3 else None,
        "var_annual_pct":    parse_pct(summary[4]) if len(summary)>4 else None,
        "max_hist_price": max_p,
        "max_hist_date": max_d,
        "var_vs_max_pct": parse_pct(summary[6]) if len(summary)>6 else None,
    }

    barris = []
    for r in rows[2:]:
        if len(r) < 2: continue
        mp, md = parse_max_hist(r[5]) if len(r) > 5 else (None, None)
        barris.append({
            "name": r[0],
            "price": parse_price(r[1]),
            "var_monthly_pct":   parse_pct(r[2]) if len(r)>2 else None,
            "var_quarterly_pct": parse_pct(r[3]) if len(r)>3 else None,
            "var_annual_pct":    parse_pct(r[4]) if len(r)>4 else None,
            "max_hist_price": mp,
            "max_hist_date": md,
            "var_vs_max_pct": parse_pct(r[6]) if len(r)>6 else None,
        })

    return {"ref_period": ref_period,
            "district_summary": district_summary,
            "barris": barris}


# ---------- main ----------
def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    parsed = {}
    for slug in DISTRICT_SLUGS:
        slug_dir = os.path.join(OUT_DIR, slug)
        os.makedirs(slug_dir, exist_ok=True)
        try:
            snaps = cdx_snapshots(slug)
        except Exception as e:
            print(f"  CDX error {slug}: {e}", file=sys.stderr)
            snaps = []
        print(f"{slug}: {len(snaps)} CDX snapshots", file=sys.stderr)
        parsed[slug] = {}
        for ts, original in snaps:
            html_path = os.path.join(slug_dir, f"{ts}.html")
            if not os.path.exists(html_path):
                wb = f"https://web.archive.org/web/{ts}id_/{original}"
                try:
                    body = http_get(wb)
                    with open(html_path, "wb") as f:
                        f.write(body)
                    time.sleep(1)  # courtesy
                except Exception as e:
                    print(f"    fetch failed {ts}: {e}", file=sys.stderr)
                    continue
            with open(html_path, encoding="utf-8", errors="replace") as f:
                html = f.read()
            try:
                p = parse_html(html)
            except Exception as e:
                print(f"    parse error {ts}: {e}", file=sys.stderr)
                p = None
            if p:
                parsed[slug][ts] = p
                print(f"    {ts} ref={p['ref_period']} d_price={p['district_summary']['price']} barris={len(p['barris'])}",
                      file=sys.stderr)

    with open(PARSED_OUT, "w") as f:
        json.dump(parsed, f, indent=2, ensure_ascii=False)
    n_snaps = sum(len(v) for v in parsed.values())
    n_rows  = sum(len(s["barris"]) for v in parsed.values() for s in v.values())
    print(f"\nwrote {PARSED_OUT}: {n_snaps} parsed snapshots, {n_rows} barri rows", file=sys.stderr)


if __name__ == "__main__":
    main()
