"""Portfolio, trade journal, and dashboard schemas."""

from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import DataQuality, DataSourceMeta, ExerciseStyle, PreservationPreference


class PortfolioPositionUpsert(BaseModel):
    ticker: str = Field(..., min_length=4, max_length=12)
    quantity: int = Field(..., ge=0)
    avg_price: float = Field(..., ge=0)
    available_for_coverage: int = Field(..., ge=0)
    preservation_preference: PreservationPreference = PreservationPreference.HIGH
    min_otm_probability: float = Field(default=0.90, ge=0.50, le=0.999)
    min_premium_yield: float = Field(default=0.005, ge=0.0, le=0.5)
    notes: str = ""


class PortfolioPositionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticker: str
    asset_name: str = ""
    quantity: int
    avg_price: float
    available_for_coverage: int
    max_contracts: int
    current_price: float | None = None
    market_value: float | None = None
    cost_basis: float
    unrealized_pnl: float | None = None
    unrealized_pnl_pct: float | None = None
    preservation_preference: PreservationPreference
    min_otm_probability: float
    min_premium_yield: float
    notes: str = ""
    has_options: bool = False
    options_count: int = 0
    data_quality: DataQuality = DataQuality.UNAVAILABLE
    updated_at: datetime | None = None


class PortfolioResponse(BaseModel):
    positions: list[PortfolioPositionOut]
    total_cost_basis: float
    total_market_value: float | None = None
    total_assets: int
    assets_with_options: int
    meta: DataSourceMeta


class CoveredCallTradeCreate(BaseModel):
    underlying: str = Field(..., min_length=4, max_length=12)
    option_symbol: str = Field(..., min_length=4, max_length=24)
    strike: float = Field(..., gt=0)
    expiration_date: date
    open_date: date | None = None
    contracts: int = Field(..., ge=1)
    contract_size: int = Field(default=100, ge=1)
    premium_per_share: float = Field(..., ge=0)
    fees: float = Field(default=0.0, ge=0)
    exercise_style: ExerciseStyle = ExerciseStyle.EUROPEAN
    is_paper: bool = True
    notes: str = ""


class CoveredCallTradeUpdate(BaseModel):
    status: str = Field(
        ..., pattern="^(OPEN|CLOSED_OTM|EXERCISED_ITM|BOUGHT_BACK)$"
    )
    close_date: date | None = None
    buyback_price_per_share: float | None = Field(default=None, ge=0)
    notes: str | None = None


class CoveredCallTradeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    underlying: str
    option_symbol: str
    strike: float
    expiration_date: date
    open_date: date
    contracts: int
    contract_size: int
    premium_per_share: float
    fees: float
    gross_premium: float
    net_premium: float
    status: str
    close_date: date | None = None
    buyback_price_per_share: float | None = None
    exercise_style: str
    is_paper: bool
    notes: str
    current_spot: float | None = None
    distance_to_strike_pct: float | None = None


class DashboardAlert(BaseModel):
    severity: str  # INFO | WARNING | DANGER
    category: str  # NEAR_STRIKE | EX_DIVIDEND | EXPIRY_SOON | DATA_MISSING
    ticker: str
    option_symbol: str | None = None
    message: str


class DashboardSummaryResponse(BaseModel):
    total_monitored_equity: float | None = None
    total_cost_basis: float
    registered_assets: int
    assets_with_live_data: int
    assets_with_options: int
    premiums_this_month: float
    avg_premium_yield_pct: float | None = None
    open_trades_count: int
    upcoming_expirations: list[CoveredCallTradeOut]
    alerts: list[DashboardAlert]
    recent_syncs: list[dict]
    meta: DataSourceMeta
