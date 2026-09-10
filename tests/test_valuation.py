from __future__ import annotations

from math import prod

import pytest
from pydantic import ValidationError

from app.valuation import (
    FACTOR_RULES,
    RULES_VERSION,
    FactorEdit,
    FactorKey,
    FactorObservation,
    FactorOverride,
    ValuationEdits,
    apply_edits,
    calculate_valuation,
)


def observation(key: FactorKey, criterion: str, confidence: float = 1) -> FactorObservation:
    return FactorObservation(
        key=key, criterion=criterion, evidence="Dato explícito del anuncio.",
        source="anuncio", confidence=confidence,
    )


def value(observations=(), overrides=None, base=3900):
    return calculate_valuation(
        base_price_m2=base, base_period="2025-Q4", area_m2=80,
        asking_price=300000, observations=list(observations), overrides=overrides,
    )


def test_missing_factors_are_neutral_and_expand_scenario() -> None:
    result = value()
    assert len(result.factors) == 7
    assert result.rules_version == RULES_VERSION
    assert result.multiplier == 1
    assert result.estimated_value == 312000
    assert result.value_low == 234000
    assert result.value_high == 390000
    assert result.discount_to_value_pct == 3.8
    assert result.uncertainty_pct == 25
    assert all(f.observation.confidence == 0 for f in result.factors)
    assert all(f.observation.source == "pendiente" for f in result.factors)
    assert all(f.proposed_coefficient == 1 and f.override is None for f in result.factors)


@pytest.mark.parametrize("rule", FACTOR_RULES, ids=lambda rule: rule.key)
def test_every_criterion_maps_to_its_exact_fixed_coefficient(rule) -> None:
    for criterion in rule.criteria:
        items = [] if criterion.id == "unknown" else [observation(rule.key, criterion.id)]
        result = value(items)
        factor = next(f for f in result.factors if f.key == rule.key)
        assert factor.proposed_coefficient == criterion.coefficient
        assert factor.applied_coefficient == criterion.coefficient
        assert rule.minimum <= criterion.coefficient <= rule.maximum


def test_factors_compound_without_double_counting_kitchen() -> None:
    result = value([
        observation(FactorKey.CONDITION, "renovated"),
        observation(FactorKey.FLOOR, "high_lift"),
        observation(FactorKey.LIGHT, "bright"),
        observation(FactorKey.KITCHEN, "modern"),
    ])
    raw = 1.125 * 1.04 * 1.055
    assert result.multiplier == round(raw, 6)
    assert result.adjusted_price_m2 == round(3900 * raw, 1)
    assert result.estimated_value == round(3900 * raw * 80)
    kitchen = next(f for f in result.factors if f.key == FactorKey.KITCHEN)
    assert kitchen.proposed_coefficient == 1
    assert kitchen.observation.criterion == "modern"
    assert kitchen.note


@pytest.mark.parametrize("maximum,expected", [(True, 1.4), (False, 0.65)])
def test_exact_global_limits_are_applied_and_reported(maximum, expected) -> None:
    overrides = {
        rule.key: FactorOverride(coefficient=rule.maximum if maximum else rule.minimum)
        for rule in FACTOR_RULES
    }
    result = value(overrides=overrides)
    raw = prod(item.coefficient for item in overrides.values())
    assert result.raw_multiplier == round(raw, 6)
    assert result.multiplier == expected
    assert result.estimated_value == round(3900 * expected * 80)
    assert any("limitado" in warning for warning in result.warnings)


def test_override_does_not_replace_evidence_or_inflate_confidence() -> None:
    source = observation(FactorKey.CONDITION, "renovated", 0.6)
    override = FactorOverride(coefficient=1.06, reason="Calidad revisada en visita")
    result = value([source], {FactorKey.CONDITION: override})
    factor = result.factors[0]
    assert factor.proposed_coefficient == 1.125
    assert factor.applied_coefficient == 1.06
    assert factor.observation == source
    assert factor.override == override
    assert result.uncertainty_pct == value([source]).uncertainty_pct


def test_manual_kitchen_overlap_is_explicit() -> None:
    result = value(
        [observation(FactorKey.CONDITION, "renovated"), observation(FactorKey.KITCHEN, "modern")],
        {FactorKey.KITCHEN: FactorOverride(coefficient=1.03)},
    )
    assert any("duplicar" in warning for warning in result.warnings)


def test_reset_removes_only_requested_manual_override() -> None:
    overrides = {
        FactorKey.CONDITION: FactorOverride(coefficient=1.06),
        FactorKey.FLOOR: FactorOverride(coefficient=0.98),
    }
    updated = apply_edits(
        overrides, ValuationEdits(changes=[FactorEdit(key=FactorKey.CONDITION, override=None)])
    )
    assert updated == {FactorKey.FLOOR: overrides[FactorKey.FLOOR]}
    assert len(overrides) == 2


@pytest.mark.parametrize("base", [None, 0, -1])
def test_absent_base_never_produces_zero_or_consensus_valuation(base) -> None:
    result = value(base=base)
    assert result.adjusted_price_m2 is None
    assert result.estimated_value is None
    assert result.value_low is None and result.value_high is None
    assert result.discount_to_value_pct is None
    assert len(result.factors) == 7
    assert any("Sin precio transaccionado" in warning for warning in result.warnings)


@pytest.mark.parametrize("rule", FACTOR_RULES, ids=lambda rule: rule.key)
def test_category_limits_accept_edges_and_reject_outside(rule) -> None:
    for coefficient in (rule.minimum, rule.maximum):
        FactorEdit(key=rule.key, override=FactorOverride(coefficient=coefficient))
    for coefficient in (rule.minimum - 0.001, rule.maximum + 0.001):
        with pytest.raises(ValidationError):
            FactorEdit(key=rule.key, override=FactorOverride(coefficient=coefficient))


@pytest.mark.parametrize("number", [float("nan"), float("inf"), -float("inf")])
def test_nonfinite_overrides_rejected(number) -> None:
    with pytest.raises(ValidationError):
        FactorOverride(coefficient=number)


def test_observations_require_valid_category_criterion_and_evidence() -> None:
    for kwargs in [
        {"key": "condition", "criterion": "high_lift", "evidence": "dato", "source": "anuncio", "confidence": 1},
        {"key": "condition", "criterion": "good", "evidence": " ", "source": "anuncio", "confidence": 1},
        {"key": "condition", "criterion": "good", "evidence": "dato", "source": "pendiente", "confidence": 1},
        {"key": "condition", "criterion": "unknown", "evidence": "", "source": "anuncio", "confidence": 0},
        {"key": "condition", "criterion": "unknown", "evidence": "", "source": "pendiente", "confidence": 1},
    ]:
        with pytest.raises(ValidationError):
            FactorObservation.model_validate(kwargs)


def test_duplicate_edits_and_observations_rejected() -> None:
    edit = FactorEdit(key=FactorKey.CONDITION, override=None)
    with pytest.raises(ValidationError):
        ValuationEdits(changes=[edit, edit])
    item = observation(FactorKey.CONDITION, "good")
    with pytest.raises(ValueError, match="duplicados"):
        value([item, item])


def test_unknown_override_must_remain_neutral() -> None:
    with pytest.raises(ValidationError, match="neutro"):
        FactorEdit(key=FactorKey.CONDITION, override=FactorOverride(
            coefficient=1.1, criterion="unknown"
        ))
