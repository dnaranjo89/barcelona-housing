from __future__ import annotations

import json
from pathlib import Path

import pytest


@pytest.fixture
def market_file(tmp_path: Path) -> Path:
    periods = ["2025-04-01", "2026-04-01"]
    payload = {
        "indicators": {
            "buy_consensus": {
                "periods": periods,
                "data": {
                    "2025-04-01": {
                        "61": {
                            "name": "la Sagrera",
                            "price": 4000,
                            "confidence": 70,
                            "spread_pct": 5,
                        }
                    },
                    "2026-04-01": {
                        "61": {
                            "name": "la Sagrera",
                            "price": 4400,
                            "confidence": 78,
                            "spread_pct": 4,
                        }
                    },
                },
            },
            "rent_consensus": {
                "periods": ["2026-05-01"],
                "data": {
                    "2026-05-01": {
                        "61": {
                            "name": "la Sagrera",
                            "price": 1500,
                            "confidence": 70,
                        }
                    }
                },
            },
            "transacted": {
                "periods": ["2025-Q4"],
                "data": {
                    "2025-Q4": {
                        "61": {"name": "la Sagrera", "price": 3900}
                    }
                },
            },
            "transactions": {
                "periods": ["2024", "2025", "2026"],
                "data": {
                    "2024": {"61": {"price": 200}, "60": {"price": 100}},
                    "2025": {"61": {"price": 220}, "60": {"price": 110}},
                    "2026": {"61": {"price": 30}, "60": {"price": 20}},
                },
            },
            "conflict_pc": {
                "periods": ["2025"],
                "data": {
                    "2025": {
                        "61": {"price": 8.0},
                        "60": {"price": 10.0},
                    }
                },
            },
        }
    }
    path = tmp_path / "datasets.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path
