from __future__ import annotations

from app.market import MarketData
from app.models import ListingInput
from app.scoring import score_listing


def test_discounted_listing_scores_better_than_expensive_listing(market_file) -> None:
    market = MarketData(market_file)
    common = {
        "title": "Piso en la Sagrera",
        "built_area_m2": 80,
        "neighborhood": "la Sagrera",
        "description": "Exterior",
    }
    cheap = score_listing(ListingInput(price=260000, **common), market, None)
    expensive = score_listing(ListingInput(price=500000, **common), market, None)
    assert cheap.opportunity_score > expensive.opportunity_score
    assert cheap.discount_to_market_pct is not None
    assert cheap.discount_to_market_pct > 0


def test_purchase_cost_includes_taxes_and_reform(market_file) -> None:
    market = MarketData(market_file)
    analysis = score_listing(
        ListingInput(
            title="Piso",
            price=300000,
            built_area_m2=75,
            neighborhood="la Sagrera",
            reform_cost_low=20000,
            reform_cost_high=40000,
        ),
        market,
        None,
    )
    assert analysis.transfer_tax == 30000
    assert analysis.other_purchase_costs == 1500
    assert analysis.acquisition_cost == 361500


def test_general_itp_is_progressive_above_600k(market_file) -> None:
    market = MarketData(market_file)
    analysis = score_listing(
        ListingInput(title="Piso", price=700000, built_area_m2=100),
        market,
        None,
    )
    assert analysis.transfer_tax == 71000


def test_neighborhood_rent_is_not_used_as_listing_yield(market_file) -> None:
    market = MarketData(market_file)
    analysis = score_listing(
        ListingInput(
            title="Piso",
            price=300000,
            built_area_m2=75,
            neighborhood="la Sagrera",
        ),
        market,
        None,
    )
    assert analysis.estimated_rent_monthly is None
    assert analysis.gross_yield_pct is None
    assert analysis.breakdown.rental_return == 0
