from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

from pypdf import PdfReader

from app.models import ListingInput

NUMERIC_FIELDS = {
    "price",
    "built_area_m2",
    "usable_area_m2",
    "bedrooms",
    "bathrooms",
    "community_monthly",
    "ibi_annual",
    "reform_cost_low",
    "reform_cost_high",
    "expected_rent_monthly",
    "tax_base_value",
    "transfer_tax_rate_pct",
    "other_purchase_cost_rate_pct",
}
BOOLEAN_FIELDS = {"has_elevator", "is_exterior"}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        value = " ".join(data.split())
        if value:
            self.parts.append(value)


@dataclass(frozen=True)
class ImportMaterial:
    structured: list[ListingInput]
    text: str
    images: list[tuple[str, bytes]]


def _parse_json(data: bytes) -> list[ListingInput]:
    payload = json.loads(data.decode("utf-8-sig"))
    if isinstance(payload, dict) and "listings" in payload:
        payload = payload["listings"]
    if isinstance(payload, dict):
        payload = [payload]
    if not isinstance(payload, list):
        raise ValueError("JSON must contain a listing, a list, or a 'listings' array")
    return [ListingInput.model_validate(item) for item in payload]


def _parse_csv(data: bytes) -> list[ListingInput]:
    text = data.decode("utf-8-sig")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        raise ValueError("CSV must include a header row")
    listings = []
    for row in reader:
        normalized: dict[str, object] = {}
        for key, value in row.items():
            if value in ("", None):
                continue
            if key in NUMERIC_FIELDS:
                normalized[key] = _spanish_number(value)
            elif key in BOOLEAN_FIELDS:
                normalized[key] = _boolean(value)
            else:
                normalized[key] = value
        listings.append(ListingInput.model_validate(normalized))
    return listings


def _spanish_number(value: str) -> float:
    compact = re.sub(r"[ €%]", "", value.strip())
    if "," in compact:
        compact = compact.replace(".", "").replace(",", ".")
    elif compact.count(".") == 1 and len(compact.rsplit(".", 1)[1]) == 3:
        compact = compact.replace(".", "")
    return float(compact)


def _boolean(value: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "si", "sí"}:
        return True
    if normalized in {"0", "false", "no"}:
        return False
    raise ValueError(f"invalid boolean value: {value}")


def _parse_pdf(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    if len(reader.pages) > 20:
        raise ValueError("PDF files are limited to 20 pages")
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _parse_html(data: bytes) -> str:
    parser = _TextExtractor()
    parser.feed(data.decode("utf-8", errors="replace"))
    return "\n".join(parser.parts)


def build_material(
    input_text: str,
    files: list[tuple[str, str, bytes]],
) -> ImportMaterial:
    structured: list[ListingInput] = []
    texts: list[str] = []
    pasted = input_text.strip()
    if pasted:
        if pasted.startswith(("{", "[")):
            try:
                structured.extend(_parse_json(pasted.encode()))
            except (json.JSONDecodeError, ValueError):
                texts.append(pasted)
        else:
            texts.append(pasted)
    images: list[tuple[str, bytes]] = []
    for filename, content_type, data in files:
        suffix = Path(filename).suffix.lower()
        if suffix == ".json" or content_type == "application/json":
            structured.extend(_parse_json(data))
        elif suffix == ".csv" or content_type == "text/csv":
            structured.extend(_parse_csv(data))
        elif suffix == ".pdf" or content_type == "application/pdf":
            texts.append(_parse_pdf(data))
        elif suffix in {".html", ".htm"} or content_type == "text/html":
            texts.append(_parse_html(data))
        elif content_type.startswith("image/"):
            images.append((content_type, data))
        elif content_type.startswith("text/"):
            texts.append(data.decode("utf-8", errors="replace"))
        else:
            raise ValueError(f"unsupported file type: {filename}")
    text = "\n\n".join(texts)
    if len(text) > 60_000:
        raise ValueError("extracted text exceeds the 60,000 character limit")
    if len(structured) > 20:
        raise ValueError("an import is limited to 20 structured listings")
    return ImportMaterial(
        structured=structured,
        text=text,
        images=images,
    )
