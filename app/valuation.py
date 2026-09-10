from __future__ import annotations

from enum import StrEnum
from math import prod
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

if TYPE_CHECKING:
    from app.models import ListingInput, OpportunityAnalysis

RULES_VERSION = "skill-v1"
TOTAL_MIN = 0.65
TOTAL_MAX = 1.40


class FactorKey(StrEnum):
    CONDITION = "condition"
    KITCHEN = "kitchen"
    FLOOR = "floor"
    LIGHT = "light"
    BUILDING = "building"
    ENERGY = "energy"
    LOCATION = "location"


class Criterion(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    label: str
    coefficient: float


class FactorRule(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: FactorKey
    label: str
    minimum: float
    maximum: float
    criteria: tuple[Criterion, ...]


def _criteria(*items: tuple[str, str, float]) -> tuple[Criterion, ...]:
    return (
        Criterion(id="unknown", label="Sin información", coefficient=1.0),
        *(Criterion(id=key, label=label, coefficient=value) for key, label, value in items),
    )


FACTOR_RULES = (
    FactorRule(
        key=FactorKey.CONDITION, label="Estado y calidades", minimum=0.75, maximum=1.15,
        criteria=_criteria(
            ("renovated", "Reforma integral reciente de calidad superior", 1.125),
            ("good", "Buen estado / reforma parcial conservada", 1.05),
            ("original", "Origen bien cuidado y habitable", 1.0),
            ("partial_reform", "Necesita reforma parcial", 0.925),
            ("full_reform", "Necesita reforma integral", 0.80),
        ),
    ),
    FactorRule(
        key=FactorKey.KITCHEN, label="Cocina y baños", minimum=1.0, maximum=1.03,
        criteria=_criteria(
            ("modern", "Cocina y baños modernos y a estrenar", 1.03),
            ("standard", "Sin mejora adicional acreditada", 1.0),
        ),
    ),
    FactorRule(
        key=FactorKey.FLOOR, label="Planta y ascensor", minimum=0.80, maximum=1.05,
        criteria=_criteria(
            ("high_lift", "Planta 3ª o superior con ascensor", 1.04),
            ("low_lift", "Bajo o 1ª con ascensor", 0.99),
            ("high_no_lift", "Planta 3ª o superior sin ascensor", 0.84),
            ("low_no_lift", "Planta 1ª o 2ª sin ascensor", 0.94),
            ("neutral", "Otra combinación conocida", 1.0),
        ),
    ),
    FactorRule(
        key=FactorKey.LIGHT, label="Luz y exteriores", minimum=0.88, maximum=1.07,
        criteria=_criteria(
            ("bright", "Exterior luminoso, sur/este y balcón o terraza", 1.055),
            ("exterior", "Exterior sin balcón / orientación norte", 1.0),
            ("courtyard", "Interior a patio de manzana amplio", 0.955),
            ("dark", "Interior a patio de luces oscuro", 0.90),
        ),
    ),
    FactorRule(
        key=FactorKey.BUILDING, label="Edificio e ITE", minimum=0.88, maximum=1.05,
        criteria=_criteria(
            ("excellent", "Finca impecable, ITE favorable sin obras pendientes", 1.04),
            ("normal", "Finca normal con ITE pasada", 1.0),
            ("defects", "ITE desfavorable con derramas inminentes", 0.91),
        ),
    ),
    FactorRule(
        key=FactorKey.ENERGY, label="Eficiencia energética", minimum=0.94, maximum=1.05,
        criteria=_criteria(
            ("efficient", "Certificado A/B o acristalamiento de alto rendimiento", 1.04),
            ("average", "Certificado C o D", 1.0),
            ("inefficient", "Certificado E/F/G y ventanas simples sin aislamiento", 0.955),
        ),
    ),
    FactorRule(
        key=FactorKey.LOCATION, label="Microzona", minimum=0.90, maximum=1.05,
        criteria=_criteria(
            ("quiet", "Calle prémium, tranquila o ajardinada", 1.04),
            ("normal", "Entorno normal acreditado", 1.0),
            ("noisy", "Calle con tráfico denso o ruido acreditado", 0.925),
        ),
    ),
)
RULES_BY_KEY = {rule.key: rule for rule in FACTOR_RULES}


def criterion_for(key: FactorKey, criterion_id: str) -> Criterion:
    for criterion in RULES_BY_KEY[key].criteria:
        if criterion.id == criterion_id:
            return criterion
    raise ValueError(f"Criterio no válido para {key}: {criterion_id}")


class FactorObservation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: FactorKey
    criterion: str = Field(max_length=40)
    evidence: str = Field(max_length=1000)
    source: Literal["anuncio", "foto", "documento", "inferencia", "pendiente"]
    confidence: float = Field(ge=0, le=1, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_evidence(self) -> FactorObservation:
        criterion_for(self.key, self.criterion)
        if self.criterion == "unknown":
            if self.confidence != 0 or self.source != "pendiente":
                raise ValueError("Un factor desconocido debe estar pendiente y tener confianza 0.")
        elif not self.evidence.strip() or self.confidence == 0 or self.source == "pendiente":
            raise ValueError("Un criterio conocido requiere evidencia, origen y confianza.")
        return self


class FactorOverride(BaseModel):
    model_config = ConfigDict(extra="forbid")

    coefficient: float = Field(ge=0.75, le=1.15, allow_inf_nan=False)
    criterion: str | None = Field(default=None, max_length=40)
    reason: str = Field(default="", max_length=500)


class FactorEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: FactorKey
    override: FactorOverride | None

    @model_validator(mode="after")
    def validate_override(self) -> FactorEdit:
        if self.override is not None:
            rule = RULES_BY_KEY[self.key]
            if not rule.minimum <= self.override.coefficient <= rule.maximum:
                raise ValueError(
                    f"{rule.label}: coeficiente permitido {rule.minimum}–{rule.maximum}."
                )
            if self.override.criterion is not None:
                criterion_for(self.key, self.override.criterion)
                if self.override.criterion == "unknown" and self.override.coefficient != 1:
                    raise ValueError("Sin información sólo permite un coeficiente neutro.")
        return self


class ValuationEdits(BaseModel):
    model_config = ConfigDict(extra="forbid")

    changes: list[FactorEdit] = Field(max_length=7)

    @model_validator(mode="after")
    def unique_factors(self) -> ValuationEdits:
        if len({change.key for change in self.changes}) != len(self.changes):
            raise ValueError("No se puede modificar un factor más de una vez.")
        return self


class ValuationFactor(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: FactorKey
    label: str
    observation: FactorObservation
    proposed_coefficient: float
    override: FactorOverride | None
    applied_coefficient: float
    note: str | None = None


class AdjustedValuation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rules_version: str
    factors: list[ValuationFactor]
    raw_multiplier: float
    multiplier: float
    base_price_m2: float | None
    base_period: str | None
    base_source: str
    adjusted_price_m2: float | None
    estimated_value: float | None
    value_low: float | None
    value_high: float | None
    discount_to_value_pct: float | None
    uncertainty_pct: float
    warnings: list[str]


def manual_overrides(valuation: AdjustedValuation | None) -> dict[FactorKey, FactorOverride]:
    if valuation is None:
        return {}
    return {factor.key: factor.override for factor in valuation.factors if factor.override is not None}


def apply_edits(
    overrides: dict[FactorKey, FactorOverride], edits: ValuationEdits
) -> dict[FactorKey, FactorOverride]:
    result = dict(overrides)
    for change in edits.changes:
        if change.override is None:
            result.pop(change.key, None)
        else:
            result[change.key] = change.override
    return result


def valuation_for_listing(
    listing: ListingInput,
    analysis: OpportunityAnalysis,
    overrides: dict[FactorKey, FactorOverride],
) -> AdjustedValuation:
    return calculate_valuation(
        base_price_m2=analysis.market.transacted_price_m2,
        base_period=analysis.market.transacted_period,
        area_m2=listing.built_area_m2,
        asking_price=listing.price,
        observations=analysis.ai.valuation_factors if analysis.ai else [],
        overrides=overrides,
    )


def calculate_valuation(
    *,
    base_price_m2: float | None,
    base_period: str | None,
    area_m2: float,
    asking_price: float,
    observations: list[FactorObservation],
    overrides: dict[FactorKey, FactorOverride] | None = None,
) -> AdjustedValuation:
    if len({item.key for item in observations}) != len(observations):
        raise ValueError("La IA ha devuelto factores duplicados.")
    by_key = {item.key: item for item in observations}
    overrides = overrides or {}
    for key, saved_override in overrides.items():
        FactorEdit(key=key, override=saved_override)
    factors: list[ValuationFactor] = []
    warnings = [
        "Coeficientes heurísticos, no calibrados: no es una tasación profesional.",
        "La horquilla es un escenario orientativo, no un intervalo estadístico de confianza.",
        "Valor en el estado actual, sin impuestos ni costes de compra; no modifica el ranking.",
    ]
    condition = by_key.get(FactorKey.CONDITION)
    condition_override = overrides.get(FactorKey.CONDITION)
    includes_kitchen = (
        condition_override.criterion == "renovated"
        if condition_override is not None and condition_override.criterion is not None
        else condition is not None and condition.criterion == "renovated"
    )
    for rule in FACTOR_RULES:
        observation = by_key.get(rule.key) or FactorObservation(
            key=rule.key, criterion="unknown", evidence="No consta información suficiente.",
            source="pendiente", confidence=0,
        )
        proposed = criterion_for(rule.key, observation.criterion).coefficient
        note = None
        if rule.key == FactorKey.KITCHEN and includes_kitchen and observation.criterion == "modern":
            proposed = 1.0
            note = "La reforma integral ya incluye cocina y baños; no se duplica la prima."
        override = overrides.get(rule.key)
        if note and override is not None and override.coefficient > 1:
            warnings.append("El ajuste manual de cocina y baños puede duplicar la prima de reforma.")
        factors.append(ValuationFactor(
            key=rule.key, label=rule.label, observation=observation,
            proposed_coefficient=proposed, override=override,
            applied_coefficient=override.coefficient if override is not None else proposed,
            note=note,
        ))
    missing = [factor.label for factor in factors if factor.observation.criterion == "unknown"]
    if missing:
        warnings.append("Sin evidencia de IA (neutral salvo ajuste manual): " + ", ".join(missing) + ".")
    raw = prod(factor.applied_coefficient for factor in factors)
    multiplier = max(TOTAL_MIN, min(TOTAL_MAX, raw))
    if raw != multiplier:
        warnings.append(f"Corrector compuesto limitado a {TOTAL_MIN}–{TOTAL_MAX}; bruto: {raw:.4f}.")
    confidence = sum(factor.observation.confidence for factor in factors) / len(factors)
    uncertainty = round(0.10 + 0.15 * (1 - confidence), 4)
    base = base_price_m2 if base_price_m2 is not None and base_price_m2 > 0 else None
    unit_price = base * multiplier if base is not None else None
    value = unit_price * area_m2 if unit_price is not None else None
    if base is None:
        warnings.append("Sin precio transaccionado de referencia: no se calcula un valor monetario.")
    else:
        warnings.append("Referencia agregada del barrio y periodo indicado; no son comparables individuales.")
    return AdjustedValuation(
        rules_version=RULES_VERSION, factors=factors,
        raw_multiplier=round(raw, 6), multiplier=round(multiplier, 6),
        base_price_m2=base, base_period=base_period,
        base_source="Open Data BCN · precio transaccionado del barrio",
        adjusted_price_m2=round(unit_price, 1) if unit_price is not None else None,
        estimated_value=round(value) if value is not None else None,
        value_low=round(value * (1 - uncertainty)) if value is not None else None,
        value_high=round(value * (1 + uncertainty)) if value is not None else None,
        discount_to_value_pct=round((1 - asking_price / value) * 100, 1) if value else None,
        uncertainty_pct=round(uncertainty * 100, 2), warnings=warnings,
    )
