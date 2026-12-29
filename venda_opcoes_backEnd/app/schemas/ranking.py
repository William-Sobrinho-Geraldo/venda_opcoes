"""Opportunity ranking schemas."""

from datetime import date
from pydantic import BaseModel, Field

from app.schemas.common import DataQuality, DataSourceMeta


class RankingWeights(BaseModel):
    otm_probability: float = Field(default=0.30, ge=0, le=1.0)
    premium_yield: float = Field(default=0.22, ge=0, le=1.0)
    otm_distance: float = Field(default=0.14, ge=0, le=1.0)
    liquidity: float = Field(default=0.14, ge=0, le=1.0)
    spread: float = Field(default=0.10, ge=0, le=1.0)
    early_exercise_safety: float = Field(default=0.05, ge=0, le=1.0)
    dividend_safety: float = Field(default=0.05, ge=0, le=1.0)


class RankedOpportunity(BaseModel):
    rank: int
    symbol: str
    underlying: str
    spot_price: float
    strike: float
    expiration_date: date
    business_days: int
    otm_distance_pct: float
    premium_used: float
    premium_source: str
    net_premium_per_share: float
    premium_yield_pct: float
    annualized_yield_pct: float
    prob_otm: float
    prob_itm: float
    prob_touch: float
    volatility_used: float
    volatility_source: str
    liquidity_score: float
    spread_pct: float | None = None
    volume: float | None = None
    open_interest: int | None = None
    exercise_style: str
    early_exercise_risk: str
    dividend_alert: str | None = None
    available_contracts: int = 0
    estimated_total_premium: float = 0.0
    attractiveness_index: float
    score_breakdown: dict[str, float]
    data_quality: DataQuality
    data_source: str


class RankingResponse(BaseModel):
    opportunities: list[RankedOpportunity]
    total_evaluated: int
    filtered_out: int
    filters_applied: dict
    weights_used: dict[str, float]
    methodology_explanation: str
    meta: DataSourceMeta
