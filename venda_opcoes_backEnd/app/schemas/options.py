"""Options chain and manual quote schemas."""

from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import DataQuality, DataSourceMeta, ExerciseStyle, OptionType


class GreeksOut(BaseModel):
    delta: float | None = None
    gamma: float | None = None
    theta_daily: float | None = None
    vega_per_1pct: float | None = None
    rho_per_1pct: float | None = None
    source: str = "black_scholes_merton"


class OptionContractOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    underlying: str
    option_type: OptionType
    exercise_style: ExerciseStyle
    strike: float
    expiration_date: date
    contract_size: int = 100
    multiplier: float = 1.0
    bid: float | None = None
    ask: float | None = None
    last_price: float | None = None
    mid_price: float | None = None
    spread: float | None = None
    spread_pct: float | None = None
    volume: float | None = None
    trades_count: int | None = None
    open_interest: int | None = None
    implied_volatility: float | None = None
    iv_source: str = "unavailable"
    delta: float | None = None
    gamma: float | None = None
    theta: float | None = None
    vega: float | None = None
    greeks_source: str = "unavailable"
    otm_distance_pct: float | None = None
    business_days_to_expiry: int | None = None
    intrinsic_value: float | None = None
    extrinsic_value: float | None = None
    quote_date: date | None = None
    data_quality: DataQuality = DataQuality.UNAVAILABLE
    data_source: str = "unknown"
    updated_at: datetime | None = None


class OptionsChainResponse(BaseModel):
    underlying: str
    spot_price: float | None = None
    expirations: list[date]
    selected_expiration: date | None = None
    historical_vol_30: float | None = None
    contracts: list[OptionContractOut]
    historical_records_count: int = 0
    meta: DataSourceMeta


class ManualOptionQuoteInput(BaseModel):
    symbol: str = Field(..., min_length=4, max_length=24)
    underlying: str = Field(..., min_length=4, max_length=12)
    option_type: OptionType = OptionType.CALL
    exercise_style: ExerciseStyle = ExerciseStyle.EUROPEAN
    strike: float = Field(..., gt=0)
    expiration_date: date
    contract_size: int = Field(default=100, ge=1)
    multiplier: float = Field(default=1.0, gt=0)
    bid: float | None = Field(default=None, ge=0)
    ask: float | None = Field(default=None, ge=0)
    last_price: float | None = Field(default=None, ge=0)
    volume: float | None = Field(default=None, ge=0)
    open_interest: int | None = Field(default=None, ge=0)
    implied_volatility: float | None = Field(default=None, gt=0, lt=5.0)
    quote_date: date | None = None
