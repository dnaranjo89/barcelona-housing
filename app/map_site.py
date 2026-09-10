from __future__ import annotations

import base64
import hashlib
from html.parser import HTMLParser
from pathlib import Path


MAP_FILES = {
    "index.html": "text/html",
    "calculadora.html": "text/html",
    "sagrera.html": "text/html",
    "datasets.json": "application/json",
    "barris.geojson": "application/geo+json",
    "sagrera_history.json": "application/json",
}
MAP_ROOT = Path(__file__).resolve().parent.parent


class _InlineScripts(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.scripts: list[str] = []
        self._parts: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script" and "src" not in dict(attrs):
            self._parts = []

    def handle_data(self, data: str) -> None:
        if self._parts is not None:
            self._parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self._parts is not None:
            self.scripts.append("".join(self._parts))
            self._parts = None


def map_content_security_policy(path: Path) -> str:
    parser = _InlineScripts()
    parser.feed(path.read_text(encoding="utf-8"))
    hashes = " ".join(
        "'sha256-" + base64.b64encode(hashlib.sha256(script.encode()).digest()).decode() + "'"
        for script in parser.scripts
    )
    return (
        "default-src 'self'; "
        f"script-src 'self' https://unpkg.com https://cdn.jsdelivr.net {hashes}; "
        "style-src 'self' 'unsafe-inline' https://unpkg.com; "
        "connect-src 'self'; "
        "img-src 'self' data: https://unpkg.com https://*.basemaps.cartocdn.com; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )
