from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.valuation import AdjustedValuation, FactorObservation


class Recommendation(StrEnum):
    DISCARD = "descartar"
    WATCH = "vigilar"
    CONTACT = "contactar"
    HIGH_PRIORITY = "prioridad_alta"


class ListingInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    external_id: str | None = Field(default=None, max_length=120)
    source_url: str | None = Field(default=None, max_length=2000)
    title: str = Field(min_length=1, max_length=500)
    price: float = Field(ge=10_000, le=100_000_000)
    built_area_m2: float = Field(gt=5, le=10_000)
    usable_area_m2: float | None = Field(default=None, gt=5, le=10_000)
    neighborhood: str | None = Field(default=None, max_length=200)
    district: str | None = Field(default=None, max_length=200)
    address: str | None = Field(default=None, max_length=500)
    bedrooms: int | None = Field(default=None, ge=0, le=100)
    bathrooms: int | None = Field(default=None, ge=0, le=100)
    floor: str | None = Field(default=None, max_length=80)
    has_elevator: bool | None = None
    is_exterior: bool | None = None
    condition: str | None = Field(default=None, max_length=120)
    community_monthly: float | None = Field(default=None, ge=0, le=20_000)
    ibi_annual: float | None = Field(default=None, ge=0, le=100_000)
    reform_cost_low: float | None = Field(default=None, ge=0, le=5_000_000)
    reform_cost_high: float | None = Field(default=None, ge=0, le=5_000_000)
    expected_rent_monthly: float | None = Field(default=None, ge=100, le=100_000)
    tax_base_value: float | None = Field(default=None, ge=10_000, le=100_000_000)
    transfer_tax_rate_pct: float | None = Field(default=None, ge=0, le=30)
    other_purchase_cost_rate_pct: float = Field(default=0.5, ge=0, le=10)
    description: str = Field(default="", max_length=30_000)
    image_urls: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("image_urls")
    @classmethod
    def validate_image_urls(cls, values: list[str]) -> list[str]:
        unique: list[str] = []
        for value in values:
            if len(value) > 2000:
                raise ValueError("image URLs cannot exceed 2,000 characters")
            parsed = urlparse(value)
            hostname = (parsed.hostname or "").lower()
            if (
                parsed.scheme != "https"
                or (hostname != "idealista.com" and not hostname.endswith(".idealista.com"))
            ):
                raise ValueError("image URLs must use an idealista.com HTTPS domain")
            if value not in unique:
                unique.append(value)
        return unique

    @model_validator(mode="after")
    def validate_ranges(self) -> ListingInput:
        if (
            self.reform_cost_low is not None
            and self.reform_cost_high is not None
            and self.reform_cost_low > self.reform_cost_high
        ):
            raise ValueError("reform_cost_low cannot exceed reform_cost_high")
        if (
            self.usable_area_m2 is not None
            and self.usable_area_m2 > self.built_area_m2 * 1.15
        ):
            raise ValueError("usable area is implausibly larger than built area")
        if not 250 <= self.price / self.built_area_m2 <= 50_000:
            raise ValueError("price per built m² is outside the supported range")
        if self.source_url:
            parsed = urlparse(self.source_url)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise ValueError("source_url must be an http(s) URL")
        return self


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    factor: str
    statement: str
    confidence: float = Field(ge=0, le=1)


class AIAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    recommendation: Recommendation
    condition_assessment: str
    renovation_cost_low: float | None = Field(default=None, ge=0, le=5_000_000)
    renovation_cost_high: float | None = Field(default=None, ge=0, le=5_000_000)
    quality_score: int = Field(ge=0, le=100)
    risk_penalty: int = Field(ge=0, le=30)
    pros: list[str] = Field(max_length=8)
    risks: list[str] = Field(max_length=8)
    questions: list[str] = Field(max_length=10)
    evidence: list[Evidence] = Field(max_length=15)
    valuation_factors: list[FactorObservation] = Field(default_factory=list, max_length=7)

    @field_validator("valuation_factors")
    @classmethod
    def unique_valuation_factors(cls, values: list[FactorObservation]) -> list[FactorObservation]:
        if len({value.key for value in values}) != len(values):
            raise ValueError("valuation_factors must have unique keys")
        return values

    @model_validator(mode="after")
    def validate_renovation(self) -> AIAnalysis:
        if (
            self.renovation_cost_low is not None
            and self.renovation_cost_high is not None
            and self.renovation_cost_low > self.renovation_cost_high
        ):
            raise ValueError("renovation_cost_low cannot exceed renovation_cost_high")
        return self


class ExtractedListings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    listings: list[ListingInput] = Field(min_length=1, max_length=100)


class MarketContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    neighborhood_code: str | None = None
    neighborhood_name: str | None = None
    buy_price_m2: float | None = None
    buy_period: str | None = None
    buy_confidence: int | None = None
    buy_spread_pct: float | None = None
    rent_monthly: float | None = None
    rent_period: str | None = None
    rent_confidence: int | None = None
    transacted_price_m2: float | None = None
    transacted_period: str | None = None
    annual_trend_pct: float | None = None
    transactions_annual: int | None = None
    transactions_period: str | None = None
    conflict_per_1000: float | None = None
    conflict_period: str | None = None


class ScoreBreakdown(BaseModel):
    model_config = ConfigDict(extra="forbid")

    market_price: float = Field(ge=0, le=40)
    rental_return: float = Field(ge=0, le=15)
    market_dynamics: float = Field(ge=0, le=15)
    property_quality: float = Field(ge=0, le=20)
    risk_resilience: float = Field(ge=0, le=10)


class OpportunityAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    price_per_m2: float
    acquisition_cost: float
    transfer_tax: float
    other_purchase_costs: float
    effective_price_per_m2: float
    estimated_rent_monthly: float | None
    gross_yield_pct: float | None
    discount_to_market_pct: float | None
    opportunity_score: int
    confidence: int
    breakdown: ScoreBreakdown
    market: MarketContext
    ai: AIAnalysis | None
    ai_used: bool
    warnings: list[str]
    valuation: AdjustedValuation | None = None


class StoredListing(BaseModel):
    id: int
    fingerprint: str
    listing: ListingInput
    analysis: OpportunityAnalysis
    first_seen_at: datetime
    updated_at: datetime
    import_run_id: int


class ImportResult(BaseModel):
    run_id: int
    imported: int
    created: int
    updated: int
    listings: list[StoredListing]
