from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from app.ai import HousingAI
from app.models import ListingInput, MarketContext
from test_api import settings
from test_valuation_api import ai_analysis


def test_analysis_sends_actual_images_and_criterion_catalog(tmp_path, market_file):
    service = HousingAI(settings(tmp_path, market_file))
    client = Mock()
    service.client = client
    analysis = ai_analysis()
    client.beta.chat.completions.parse.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(parsed=analysis))]
    )
    url = "https://img4.idealista.com/blur/photo.webp"
    listing = ListingInput(
        title="Piso", price=300000, built_area_m2=80, image_urls=[url]
    )
    result = service.analyze(listing, MarketContext())
    assert result is analysis
    request = client.beta.chat.completions.parse.call_args.kwargs
    messages = request["messages"]
    assert "Catálogo de criterios" in messages[0]["content"]
    assert "No deduzcas orientación" in messages[0]["content"]
    assert '"high_no_lift"' in messages[0]["content"]
    content = messages[1]["content"]
    assert content[0]["type"] == "text"
    assert content[1] == {
        "type": "image_url", "image_url": {"url": url, "detail": "auto"},
    }


def test_ai_rejects_duplicate_factor_categories():
    analysis = ai_analysis().model_dump()
    analysis["valuation_factors"] *= 2
    with pytest.raises(ValidationError, match="unique keys"):
        type(ai_analysis()).model_validate(analysis)


def test_legacy_ai_payloads_default_to_no_observations():
    analysis = ai_analysis().model_dump()
    analysis.pop("valuation_factors")
    assert type(ai_analysis()).model_validate(analysis).valuation_factors == []
