"""Backtesting and model calibration schemas."""

from datetime import date
from pydantic import BaseModel, Field

from app.schemas.common import DataSourceMeta


class BacktestRequest(BaseModel):
    ticker: str
    start_date: date | None = None
    end_date: date | None = None
    otm_distance_pct: float = Field(default=5.0, ge=0.0, le=50.0)
    days_to_expiration: int = Field(default=21, ge=5, le=126)
    launch_frequency_days: int = Field(default=21, ge=5, le=126)
    selection_criterion: str = Field(
        default="closest_otm", pattern="^(closest_otm|highest_premium_in_range)$"
    )
    reinvest_premiums: bool = False
    mode: str = Field(
        default="auto", pattern="^(auto|historical_options|synthetic_model)$"
    )
    risk_free_rate: float = Field(default=0.1325, ge=0, le=1.0)
    volatility_window: int = Field(default=60, ge=20, le=252)
    brokerage_per_order: float = Field(default=0.0, ge=0)
    b3_emoluments_rate: float = Field(default=0.0003, ge=0, le=0.05)
    min_volume: float = Field(default=0.0, ge=0)
    use_bid_price: bool = True
    initial_shares: int = Field(default=1000, ge=100)


class BacktestTradeItem(BaseModel):
    entry_date: date
    expiry_date: date
    symbol: str
    spot_entry: float
    spot_expiry: float
    strike: float
    otm_pct: float
    premium_received: float
    fees: float
    net_premium: float
    outcome: str  # OTM | ITM
    assigned: bool
    strategy_pnl_period: float
    buy_hold_pnl_period: float
    predicted_prob_itm_hv: float | None = None
    predicted_prob_itm_mc: float | None = None
    vol_used_at_entry: float | None = None
    is_synthetic: bool = False


class CalibrationBin(BaseModel):
    bin_label: str
    predicted_mean: float
    observed_rate: float
    count: int


class ModelCalibrationSummary(BaseModel):
    model_name: str
    brier_score: float | None = None
    log_loss: float | None = None
    sample_size: int = 0
    calibration_bins: list[CalibrationBin] = Field(default_factory=list)


class BacktestEquityPoint(BaseModel):
    date: date
    strategy_value: float
    buy_hold_value: float
    cumulative_premiums: float
    exercise_rate_running: float


class BacktestResponse(BaseModel):
    ticker: str
    mode_used: str  # historical_options | synthetic_model
    is_synthetic: bool
    total_trades: int
    trades_otm: int
    trades_itm: int
    exercise_rate_pct: float
    times_delivered: int
    avg_premium_per_share: float
    avg_premium_yield_pct: float
    cumulative_premiums_per_share: float
    cumulative_premiums_total: float
    cumulative_premium_yield_pct: float
    strategy_final_value: float
    buy_hold_final_value: float
    strategy_return_pct: float
    buy_hold_return_pct: float
    excess_return_pct: float
    trades: list[BacktestTradeItem]
    equity_curve: list[BacktestEquityPoint]
    calibration: list[ModelCalibrationSummary]
    meta: DataSourceMeta
