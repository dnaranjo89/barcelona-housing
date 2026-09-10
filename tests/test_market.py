from __future__ import annotations

from app.market import MarketData


def test_market_context_uses_completed_transaction_year(market_file) -> None:
    market = MarketData(market_file)
    context = market.context("Sagrera")
    assert context.neighborhood_code == "61"
    assert context.buy_price_m2 == 4400
    assert context.annual_trend_pct == 10
    assert context.transactions_annual == 220
    assert context.transactions_period == "2025"
