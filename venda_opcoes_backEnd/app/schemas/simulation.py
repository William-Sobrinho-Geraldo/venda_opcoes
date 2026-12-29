"""Simulation schemas: Black-Scholes, probability, Monte Carlo, Covered Call, Strikes."""

from datetime import date
from pydantic import BaseModel, Field

from app.schemas.common import DataSourceMeta, ExerciseStyle


class DividendCashflow(BaseModel):
    ex_date: date | None = None
    amount_per_share: float = Field(..., ge=0)
    days_to_ex_date: int | None = Field(default=None, ge=0)


class ProbabilityRequest(BaseModel):
    ticker: str | None = None
    spot_price: float = Field(..., gt=0)
    strike: float = Field(..., gt=0)
    business_days: int = Field(..., ge=1, le=1260)
    risk_free_rate: float = Field(default=0.1325, ge=0, le=1.0)
    volatility: float | None = Field(default=None, gt=0.001, le=5.0)
    volatility_window: int = Field(default=60, ge=10, le=504)
    implied_volatility: float | None = Field(default=None, gt=0.001, le=5.0)
    dividend_yield: float = Field(default=0.0, ge=0, le=0.5)
    discrete_dividends: list[DividendCashflow] = Field(default_factory=list)
    option_delta: float | None = Field(default=None, ge=-1.0, le=1.0)
    market_option_price: float | None = Field(default=None, ge=0)
    num_simulations: int = Field(default=20000, ge=1000, le=200000)
    seed: int | None = None


class MethodProbabilityEstimate(BaseModel):
    method_key: str
    method_label: str
    volatility_used: float | None = None
    volatility_source: str
    prob_itm: float | None = None
    prob_otm: float | None = None
    prob_touch: float | None = None
    notes: str = ""


class ProbabilityResponse(BaseModel):
    spot_price: float
    strike: float
    otm_distance_pct: float
    business_days: int
    time_years: float
    risk_free_rate: float
    theoretical_price: float | None = None
    solved_iv: float | None = None
    greeks: dict[str, float | None]
    estimates: list[MethodProbabilityEstimate]
    delta_explanation: str
    meta: DataSourceMeta


class MonteCarloRequest(BaseModel):
    ticker: str | None = None
    spot_price: float = Field(..., gt=0)
    strike: float = Field(..., gt=0)
    business_days: int = Field(..., ge=1, le=1260)
    risk_free_rate: float = Field(default=0.1325, ge=0, le=1.0)
    volatility: float = Field(..., gt=0.001, le=5.0)
    volatility_source: str = "historical"
    dividend_yield: float = Field(default=0.0, ge=0, le=0.5)
    discrete_dividends: list[DividendCashflow] = Field(default_factory=list)
    num_simulations: int = Field(default=10000, ge=1000, le=200000)
    method: str = Field(default="gbm", pattern="^(gbm|bootstrap)$")
    historical_log_returns: list[float] | None = None
    seed: int | None = None
    histogram_bins: int = Field(default=40, ge=10, le=100)


class HistogramBin(BaseModel):
    bin_start: float
    bin_end: float
    midpoint: float
    count: int
    density_pct: float
    is_itm: bool


class SamplePath(BaseModel):
    step: int
    values: list[float]


class MonteCarloResponse(BaseModel):
    method: str
    method_label: str
    num_simulations: int
    business_days: int
    spot_price: float
    strike: float
    volatility_used: float
    volatility_source: str
    risk_free_rate: float
    prob_itm: float
    prob_otm: float
    prob_touch: float
    mean_terminal: float
    median_terminal: float
    std_terminal: float
    percentiles: dict[str, float]
    histogram: list[HistogramBin]
    sample_paths: list[dict[str, float]]
    meta: DataSourceMeta


class CoveredCallRequest(BaseModel):
    ticker: str
    spot_price: float = Field(..., gt=0)
    avg_acquisition_price: float = Field(..., gt=0)
    strike: float = Field(..., gt=0)
    expiration_date: date | None = None
    business_days: int = Field(default=21, ge=1, le=1260)
    premium_per_share: float = Field(..., ge=0)
    shares_quantity: int = Field(..., ge=1)
    contracts_quantity: int = Field(..., ge=1)
    contract_size: int = Field(default=100, ge=1)
    exercise_style: ExerciseStyle = ExerciseStyle.EUROPEAN
    risk_free_rate: float = Field(default=0.1325, ge=0, le=1.0)
    volatility: float = Field(default=0.30, gt=0.001, le=5.0)
    implied_volatility: float | None = Field(default=None, gt=0.001, le=5.0)
    expected_dividends_per_share: float = Field(default=0.0, ge=0)
    days_to_ex_dividend: int | None = Field(default=None, ge=0)
    accumulated_prior_premiums: float = Field(default=0.0, ge=0)
    brokerage_per_order: float = Field(default=0.0, ge=0)
    b3_emoluments_rate: float = Field(default=0.0003, ge=0, le=0.05)
    income_tax_rate: float = Field(default=0.15, ge=0, le=0.5)
    include_exercise_fees: bool = True


class BuybackScenario(BaseModel):
    label: str
    scenario_type: str  # PROFIT | BREAKEVEN | LOSS
    spot_shock_pct: float
    hypothetical_spot: float
    days_remaining: int
    iv_used: float
    estimated_buyback_per_share: float
    total_buyback_cost: float
    net_pnl: float
    net_pnl_pct_of_premium: float


class EarlyExerciseAlert(BaseModel):
    applies: bool
    risk_level: str  # NONE | LOW | MEDIUM | HIGH
    exercise_style: ExerciseStyle
    intrinsic_value: float
    extrinsic_value: float
    expected_dividend: float
    days_to_ex_dividend: int | None = None
    message: str


class CoveredCallResponse(BaseModel):
    ticker: str
    covered_shares: int
    uncovered_shares: int
    position_market_value: float
    covered_market_value: float
    covered_acquisition_cost: float
    gross_premium: float
    open_fees: float
    net_premium: float
    premium_return_on_spot_pct: float
    premium_return_on_capital_pct: float
    annualized_premium_return_pct: float
    breakeven_vs_spot: float
    breakeven_vs_avg_price: float
    otm_distance_pct: float
    outcome_otm: dict[str, float]
    outcome_itm: dict[str, float]
    buyback_scenarios: list[BuybackScenario]
    early_exercise_alert: EarlyExerciseAlert
    tax_disclaimer: str
    payoff_curve: list[dict[str, float]]
    meta: DataSourceMeta


class StrikesSimulationRequest(BaseModel):
    ticker: str
    expiration_date: date | None = None
    business_days: int | None = Field(default=None, ge=1, le=1260)
    spot_price: float | None = Field(default=None, gt=0)
    contracts_quantity: int = Field(default=1, ge=1)
    contract_size: int = Field(default=100, ge=1)
    volatility_window: int = Field(default=60, ge=10, le=504)
    risk_free_rate: float = Field(default=0.1325, ge=0, le=1.0)
    dividend_yield: float = Field(default=0.0, ge=0, le=0.5)
    otm_offsets_pct: list[float] = Field(
        default_factory=lambda: [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0]
    )
    use_theoretical_if_missing: bool = False
    num_simulations: int = Field(default=15000, ge=2000, le=100000)


class StrikeRow(BaseModel):
    symbol: str | None = None
    strike: float
    otm_distance_pct: float
    premium_bid: float | None = None
    premium_ask: float | None = None
    premium_last: float | None = None
    premium_used: float | None = None
    premium_source: str
    total_premium_gross: float | None = None
    premium_return_pct: float | None = None
    annualized_return_pct: float | None = None
    implied_volatility: float | None = None
    delta: float | None = None
    gamma: float | None = None
    theta_daily: float | None = None
    vega: float | None = None
    prob_itm: float
    prob_otm: float
    prob_touch: float
    prob_itm_mc: float | None = None
    prob_otm_mc: float | None = None
    prob_touch_mc: float | None = None
    prob_itm_delta: float | None = None
    exercise_risk_label: str  # MUITO BAIXO | BAIXO | MODERADO | ALTO | MUITO ALTO
    exercise_style: str = "EUROPEAN"
    is_real_contract: bool = False
    is_simulated_premium: bool = False
    open_interest: int | None = None
    volume: float | None = None


class StrikesSimulationResponse(BaseModel):
    ticker: str
    spot_price: float | None = None
    expiration_date: date | None = None
    business_days: int
    volatility_used: float | None = None
    volatility_window: int
    volatility_source: str
    mode: str  # REAL_CHAIN | THEORETICAL_NO_CHAIN | UNAVAILABLE
    contracts_quantity: int
    contract_size: int
    rows: list[StrikeRow]
    meta: DataSourceMeta
