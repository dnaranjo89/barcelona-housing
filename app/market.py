from __future__ import annotations

import json
import statistics
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any

from app.models import MarketContext


def normalize_name(value: str) -> str:
    ascii_value = "".join(
        char
        for char in unicodedata.normalize("NFKD", value)
        if not unicodedata.combining(char)
    )
    cleaned = "".join(char.lower() if char.isalnum() else " " for char in ascii_value)
    return " ".join(cleaned.split())


class MarketData:
    def __init__(self, path: Path) -> None:
        with path.open(encoding="utf-8") as handle:
            payload = json.load(handle)
        self.indicators: dict[str, dict[str, Any]] = payload["indicators"]
        self._names: dict[str, str] = {}
        for indicator_name in ("buy_consensus", "rent_consensus", "transacted"):
            indicator = self.indicators[indicator_name]
            for period in reversed(indicator["periods"]):
                for code, cell in indicator["data"].get(period, {}).items():
                    name = cell.get("name")
                    if name:
                        self._names.setdefault(normalize_name(name), code)
        self._aliases = {
            "sagrada familia": "06",
            "poble sec": "11",
            "la sagrera": "61",
            "sagrera": "61",
            "dreta de l eixample": "07",
            "antiga esquerra de l eixample": "08",
            "nova esquerra de l eixample": "09",
        }

    def resolve_code(self, neighborhood: str | None) -> str | None:
        if not neighborhood:
            return None
        normalized = normalize_name(neighborhood)
        direct = self._names.get(normalized) or self._aliases.get(normalized)
        if direct:
            return direct
        candidates = [
            (name, code)
            for name, code in self._names.items()
            if normalized in name or name in normalized
        ]
        if len({code for _, code in candidates}) == 1:
            return candidates[0][1]
        return None

    def _latest_cell(
        self, indicator_name: str, code: str
    ) -> tuple[str | None, dict[str, Any] | None]:
        indicator = self.indicators[indicator_name]
        for period in reversed(indicator["periods"]):
            cell = indicator["data"].get(period, {}).get(code)
            if cell:
                return period, cell
        return None, None

    def _buy_trend(self, code: str) -> float | None:
        indicator = self.indicators["buy_consensus"]
        points = [
            (period, indicator["data"].get(period, {}).get(code))
            for period in indicator["periods"]
        ]
        points = [(period, cell) for period, cell in points if cell and cell.get("price")]
        if len(points) < 2:
            return None
        latest_period, latest_cell = points[-1]
        latest_date = date.fromisoformat(latest_period)
        target_ordinal = latest_date.year * 12 + latest_date.month - 12
        previous_cell = None
        for period, cell in reversed(points[:-1]):
            point_date = date.fromisoformat(period)
            ordinal = point_date.year * 12 + point_date.month
            if ordinal <= target_ordinal:
                previous_cell = cell
                break
        if previous_cell is None:
            return None
        latest = float(latest_cell["price"])
        previous = float(previous_cell["price"])
        if not previous:
            return None
        return round((latest / previous - 1) * 100, 1)

    def context(self, neighborhood: str | None) -> MarketContext:
        code = self.resolve_code(neighborhood)
        if code is None:
            return MarketContext()
        buy_period, buy = self._latest_cell("buy_consensus", code)
        rent_period, rent = self._latest_cell("rent_consensus", code)
        sold_period, sold = self._latest_cell("transacted", code)
        conflict_period, conflict = self._latest_cell("conflict_pc", code)

        transactions_indicator = self.indicators["transactions"]
        transaction_period = None
        transactions = None
        for period in reversed(transactions_indicator["periods"]):
            # The current-year annual file is partial, so prefer the latest
            # completed year whenever one is available.
            if period == transactions_indicator["periods"][-1] and len(
                transactions_indicator["periods"]
            ) > 1:
                continue
            cell = transactions_indicator["data"].get(period, {}).get(code)
            if cell:
                transaction_period = period
                transactions = cell
                break

        name = None
        for cell in (buy, rent, sold):
            if cell and cell.get("name"):
                name = cell["name"]
                break
        return MarketContext(
            neighborhood_code=code,
            neighborhood_name=name,
            buy_price_m2=buy.get("price") if buy else None,
            buy_period=buy_period,
            buy_confidence=buy.get("confidence") if buy else None,
            buy_spread_pct=buy.get("spread_pct") if buy else None,
            rent_monthly=rent.get("price") if rent else None,
            rent_period=rent_period,
            rent_confidence=rent.get("confidence") if rent else None,
            transacted_price_m2=sold.get("price") if sold else None,
            transacted_period=sold_period,
            annual_trend_pct=self._buy_trend(code),
            transactions_annual=(
                int(transactions["price"]) if transactions else None
            ),
            transactions_period=transaction_period,
            conflict_per_1000=conflict.get("price") if conflict else None,
            conflict_period=conflict_period,
        )

    def transaction_percentile(self, value: int | None, period: str | None) -> float:
        if value is None or period is None:
            return 0.5
        cells = self.indicators["transactions"]["data"].get(period, {})
        values = sorted(
            int(cell["price"])
            for cell in cells.values()
            if cell.get("price") is not None
        )
        if not values:
            return 0.5
        return sum(candidate <= value for candidate in values) / len(values)

    def conflict_median(self, period: str | None) -> float | None:
        if period is None:
            return None
        values = [
            float(cell["price"])
            for cell in self.indicators["conflict_pc"]["data"].get(period, {}).values()
            if cell.get("price") is not None
        ]
        return statistics.median(values) if values else None
