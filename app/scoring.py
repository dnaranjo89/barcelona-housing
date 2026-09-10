from __future__ import annotations

from app.market import MarketData
from app.models import (
    AIAnalysis,
    ListingInput,
    OpportunityAnalysis,
    ScoreBreakdown,
)
from app.valuation import calculate_valuation

def general_itp(price: float) -> float:
    """Catalonia general TPO scale effective from 27 June 2025."""
    remaining = price
    tax = 0.0
    for width, rate in (
        (600_000.0, 0.10),
        (300_000.0, 0.11),
        (600_000.0, 0.12),
    ):
        band = min(remaining, width)
        tax += band * rate
        remaining -= band
        if remaining <= 0:
            return tax
    return tax + remaining * 0.13


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def _linear(value: float, low: float, high: float, points: float) -> float:
    if high <= low:
        raise ValueError("high must be greater than low")
    return _clamp((value - low) / (high - low), 0, 1) * points


def score_listing(
    listing: ListingInput,
    market_data: MarketData,
    ai: AIAnalysis | None,
) -> OpportunityAnalysis:
    market = market_data.context(listing.neighborhood)
    ai_reform_low = ai.renovation_cost_low if ai else None
    ai_reform_high = ai.renovation_cost_high if ai else None
    reform_low = listing.reform_cost_low
    reform_high = listing.reform_cost_high
    if reform_low is None:
        reform_low = ai_reform_low or 0
    if reform_high is None:
        reform_high = ai_reform_high if ai_reform_high is not None else reform_low
    reform_mid = (reform_low + reform_high) / 2

    tax_base = max(listing.price, listing.tax_base_value or listing.price)
    transfer_tax = (
        tax_base * listing.transfer_tax_rate_pct / 100
        if listing.transfer_tax_rate_pct is not None
        else general_itp(tax_base)
    )
    other_purchase_costs = listing.price * listing.other_purchase_cost_rate_pct / 100
    acquisition_cost = (
        listing.price + transfer_tax + other_purchase_costs + reform_mid
    )
    price_per_m2 = listing.price / listing.built_area_m2
    effective_price_per_m2 = acquisition_cost / listing.built_area_m2

    discount = None
    market_points = 14.0
    if market.buy_price_m2:
        discount = (market.buy_price_m2 / effective_price_per_m2 - 1) * 100
        market_points = _linear(discount, -12, 18, 40)

    rent = listing.expected_rent_monthly
    yield_pct = rent * 12 / acquisition_cost * 100 if rent else None
    rental_points = _linear(yield_pct, 1.5, 5.5, 15) if yield_pct else 0.0

    trend_points = (
        _linear(market.annual_trend_pct, -8, 10, 8)
        if market.annual_trend_pct is not None
        else 4.0
    )
    liquidity = market_data.transaction_percentile(
        market.transactions_annual, market.transactions_period
    )
    dynamics_points = trend_points + liquidity * 7

    quality_points = (ai.quality_score / 100 * 20) if ai else 10.0
    risk_penalty = ai.risk_penalty if ai else 5
    conflict_median = market_data.conflict_median(market.conflict_period)
    if (
        market.conflict_per_1000 is not None
        and conflict_median
        and market.conflict_per_1000 > conflict_median * 1.5
    ):
        risk_penalty += 2
    risk_points = _clamp(10 - risk_penalty / 3, 0, 10)

    breakdown = ScoreBreakdown(
        market_price=round(market_points, 1),
        rental_return=round(rental_points, 1),
        market_dynamics=round(dynamics_points, 1),
        property_quality=round(quality_points, 1),
        risk_resilience=round(risk_points, 1),
    )
    score = round(
        breakdown.market_price
        + breakdown.rental_return
        + breakdown.market_dynamics
        + breakdown.property_quality
        + breakdown.risk_resilience
    )

    confidence_parts = [
        market.buy_confidence or 20,
        market.rent_confidence or 20,
        85 if listing.neighborhood else 20,
        85 if listing.description else 45,
        80 if ai else 35,
    ]
    confidence = round(sum(confidence_parts) / len(confidence_parts))
    warnings: list[str] = []
    if market.neighborhood_code is None:
        warnings.append("No se ha podido asociar el anuncio a un barrio del dataset.")
    if not market.buy_price_m2:
        warnings.append("No hay referencia de compra disponible para este barrio.")
    if not market.rent_monthly:
        warnings.append("No hay referencia de alquiler disponible para este barrio.")
    if rent is None:
        warnings.append(
            "La rentabilidad no puntúa: falta un alquiler esperado para este inmueble."
        )
    if not ai:
        warnings.append("La puntuación cualitativa usa valores neutrales porque la IA no se ejecutó.")
    if listing.usable_area_m2 is None:
        warnings.append("No consta la superficie útil; la comparación usa m² construidos.")
    if reform_mid == 0 and listing.condition:
        warnings.append("No se ha incluido un presupuesto de reforma en el coste efectivo.")
    if listing.transfer_tax_rate_pct is None:
        warnings.append(
            "Se aplica el ITP general de Cataluña; revisa si corresponde IVA, un tipo reducido o el 20%."
        )
    if listing.tax_base_value is None:
        warnings.append(
            "No consta el valor de referencia; el impuesto se calcula sobre el precio anunciado."
        )

    return OpportunityAnalysis(
        price_per_m2=round(price_per_m2, 1),
        acquisition_cost=round(acquisition_cost, 0),
        transfer_tax=round(transfer_tax, 0),
        other_purchase_costs=round(other_purchase_costs, 0),
        effective_price_per_m2=round(effective_price_per_m2, 1),
        estimated_rent_monthly=rent,
        gross_yield_pct=round(yield_pct, 2) if yield_pct else None,
        discount_to_market_pct=round(discount, 1) if discount is not None else None,
        opportunity_score=int(_clamp(score, 0, 100)),
        confidence=int(_clamp(confidence, 0, 100)),
        breakdown=breakdown,
        market=market,
        ai=ai,
        ai_used=ai is not None,
        warnings=warnings,
        valuation=calculate_valuation(
            base_price_m2=market.transacted_price_m2,
            base_period=market.transacted_period,
            area_m2=listing.built_area_m2,
            asking_price=listing.price,
            observations=ai.valuation_factors if ai else [],
        ),
    )
