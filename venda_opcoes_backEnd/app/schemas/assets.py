"""Asset, price history, corporate event, and volatility schemas."""

from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import DataQuality, DataSourceMeta


class AssetSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ticker: str
    name: str
    sector: str
    currency: str = "BRL"
    lot_size: int = 100
    current_price: float | None = None
    previous_close: float | None = None
    change_pct: float | None = None
    volume: float | None = None
    quote_timestamp: datetime | None = None
    data_quality: DataQuality = DataQuality.UNAVAILABLE
    data_source: str = "none"
    updated_at: datetime | None = None
    history_rows: int = 0
    options_count: int = 0
    latest_hv_30: float | None = None


class PriceBar(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trade_date: date
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float
    adjusted_close: float | None = None
    volume: float | None = None
    trades_count: int | None = None
    data_quality: DataQuality = DataQuality.HISTORICAL
    data_source: str = "unknown"


class CorporateEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticker: str
    event_type: str
    ex_date: date
    payment_date: date | None = None
    amount: float
    description: str = ""
    data_source: str = "unknown"


class VolatilityWindows(BaseModel):
    hv_30: float | None = None
    hv_60: float | None = None
    hv_90: float | None = None
    hv_180: float | None = None
    hv_252: float | None = None
    realized_10: float | None = None
    realized_20: float | None = None
    sample_size: int = 0
    annualization_factor: int = 252
    method: str = "log_returns_sample_std"


class VolatilityPoint(BaseModel):
    trade_date: date
    hv_30: float | None = None
    hv_60: float | None = None
    hv_90: float | None = None
    hv_180: float | None = None
    hv_252: float | None = None


class AssetHistoryResponse(BaseModel):
    ticker: str
    asset: AssetSummary
    bars: list[PriceBar]
    events: list[CorporateEventOut]
    volatility: VolatilityWindows
    volatility_series: list[VolatilityPoint]
    meta: DataSourceMeta


class AssetCreateOrUpdate(BaseModel):
    ticker: str = Field(..., min_length=4, max_length=12)
    name: str = ""
    sector: str = ""
    lot_size: int = Field(default=100, ge=1)
    current_price: float | None = Field(default=None, gt=0)
