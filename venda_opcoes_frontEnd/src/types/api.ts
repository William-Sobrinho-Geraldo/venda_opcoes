export type DataQuality =
  | 'REAL_TIME'
  | 'DELAYED'
  | 'HISTORICAL'
  | 'MANUAL'
  | 'UNAVAILABLE'

export type ExerciseStyle = 'AMERICAN' | 'EUROPEAN' | 'UNKNOWN'
export type PreservationPreference = 'HIGH' | 'MEDIUM' | 'LOW'

export interface DataSourceMeta {
  source: string
  quality: DataQuality
  updated_at?: string | null
  is_simulated: boolean
  disclaimer: string
  warnings: string[]
}

export interface AssetSummary {
  ticker: string
  name: string
  sector: string
  currency: string
  lot_size: number
  current_price: number | null
  previous_close: number | null
  change_pct: number | null
  volume: number | null
  quote_timestamp: string | null
  data_quality: DataQuality
  data_source: string
  updated_at: string | null
  history_rows: number
  options_count: number
  latest_hv_30: number | null
}

export interface PriceBar {
  trade_date: string
  open: number | null
  high: number | null
  low: number | null
  close: number
  adjusted_close: number | null
  volume: number | null
  trades_count: number | null
  data_quality: DataQuality
  data_source: string
}

export interface CorporateEvent {
  id: number
  ticker: string
  event_type: string
  ex_date: string
  payment_date: string | null
  amount: number
  description: string
  data_source: string
}

export interface VolatilityWindows {
  hv_30: number | null
  hv_60: number | null
  hv_90: number | null
  hv_180: number | null
  hv_252: number | null
  realized_10: number | null
  realized_20: number | null
  sample_size: number
  annualization_factor: number
  method: string
}

export interface VolatilityPoint {
  trade_date: string
  hv_30: number | null
  hv_60: number | null
  hv_90: number | null
  hv_180: number | null
  hv_252: number | null
}

export interface AssetHistoryResponse {
  ticker: string
  asset: AssetSummary
  bars: PriceBar[]
  events: CorporateEvent[]
  volatility: VolatilityWindows
  volatility_series: VolatilityPoint[]
  meta: DataSourceMeta
}

export interface OptionContract {
  symbol: string
  underlying: string
  option_type: 'CALL' | 'PUT'
  exercise_style: ExerciseStyle
  strike: number
  expiration_date: string
  contract_size: number
  multiplier: number
  bid: number | null
  ask: number | null
  last_price: number | null
  mid_price: number | null
  spread: number | null
  spread_pct: number | null
  volume: number | null
  trades_count: number | null
  open_interest: number | null
  implied_volatility: number | null
  iv_source: string
  delta: number | null
  gamma: number | null
  theta: number | null
  vega: number | null
  greeks_source: string
  otm_distance_pct: number | null
  business_days_to_expiry: number | null
  intrinsic_value: number | null
  extrinsic_value: number | null
  quote_date: string | null
  data_quality: DataQuality
  data_source: string
  updated_at: string | null
}

export interface OptionsChainResponse {
  underlying: string
  spot_price: number | null
  expirations: string[]
  selected_expiration: string | null
  historical_vol_30: number | null
  contracts: OptionContract[]
  historical_records_count: number
  meta: DataSourceMeta
}

export interface MethodProbabilityEstimate {
  method_key: string
  method_label: string
  volatility_used: number | null
  volatility_source: string
  prob_itm: number | null
  prob_otm: number | null
  prob_touch: number | null
  notes: string
}

export interface ProbabilityResponse {
  spot_price: number
  strike: number
  otm_distance_pct: number
  business_days: number
  time_years: number
  risk_free_rate: number
  theoretical_price: number | null
  solved_iv: number | null
  greeks: Record<string, number | null>
  estimates: MethodProbabilityEstimate[]
  delta_explanation: string
  meta: DataSourceMeta
}

export interface HistogramBin {
  bin_start: number
  bin_end: number
  midpoint: number
  count: number
  density_pct: number
  is_itm: boolean
}

export interface MonteCarloResponse {
  method: string
  method_label: string
  num_simulations: number
  business_days: number
  spot_price: number
  strike: number
  volatility_used: number
  volatility_source: string
  risk_free_rate: number
  prob_itm: number
  prob_otm: number
  prob_touch: number
  mean_terminal: number
  median_terminal: number
  std_terminal: number
  percentiles: Record<string, number>
  histogram: HistogramBin[]
  sample_paths: Array<Record<string, number>>
  meta: DataSourceMeta
}

export interface BuybackScenario {
  label: string
  scenario_type: 'PROFIT' | 'BREAKEVEN' | 'LOSS'
  spot_shock_pct: number
  hypothetical_spot: number
  days_remaining: number
  iv_used: number
  estimated_buyback_per_share: number
  total_buyback_cost: number
  net_pnl: number
  net_pnl_pct_of_premium: number
}

export interface EarlyExerciseAlert {
  applies: boolean
  risk_level: 'NONE' | 'LOW' | 'MEDIUM' | 'HIGH'
  exercise_style: ExerciseStyle
  intrinsic_value: number
  extrinsic_value: number
  expected_dividend: number
  days_to_ex_dividend: number | null
  message: string
}

export interface CoveredCallResponse {
  ticker: string
  covered_shares: number
  uncovered_shares: number
  position_market_value: number
  covered_market_value: number
  covered_acquisition_cost: number
  gross_premium: number
  open_fees: number
  net_premium: number
  premium_return_on_spot_pct: number
  premium_return_on_capital_pct: number
  annualized_premium_return_pct: number
  breakeven_vs_spot: number
  breakeven_vs_avg_price: number
  otm_distance_pct: number
  outcome_otm: Record<string, number>
  outcome_itm: Record<string, number>
  buyback_scenarios: BuybackScenario[]
  early_exercise_alert: EarlyExerciseAlert
  tax_disclaimer: string
  payoff_curve: Array<{
    price: number
    covered_call_pnl: number
    buy_and_hold_pnl: number
    option_only_pnl: number
  }>
  meta: DataSourceMeta
}

export interface StrikeRow {
  symbol: string | null
  strike: number
  otm_distance_pct: number
  premium_bid: number | null
  premium_ask: number | null
  premium_last: number | null
  premium_used: number | null
  premium_source: string
  total_premium_gross: number | null
  premium_return_pct: number | null
  annualized_return_pct: number | null
  implied_volatility: number | null
  delta: number | null
  gamma: number | null
  theta_daily: number | null
  vega: number | null
  prob_itm: number
  prob_otm: number
  prob_touch: number
  prob_itm_mc: number | null
  prob_otm_mc: number | null
  prob_touch_mc: number | null
  prob_itm_delta: number | null
  exercise_risk_label: string
  exercise_style: string
  is_real_contract: boolean
  is_simulated_premium: boolean
  open_interest: number | null
  volume: number | null
}

export interface StrikesSimulationResponse {
  ticker: string
  spot_price: number | null
  expiration_date: string | null
  business_days: number
  volatility_used: number | null
  volatility_window: number
  volatility_source: string
  mode: 'REAL_CHAIN' | 'THEORETICAL_NO_CHAIN' | 'UNAVAILABLE'
  contracts_quantity: number
  contract_size: number
  rows: StrikeRow[]
  meta: DataSourceMeta
}

export interface BacktestTradeItem {
  entry_date: string
  expiry_date: string
  symbol: string
  spot_entry: number
  spot_expiry: number
  strike: number
  otm_pct: number
  premium_received: number
  fees: number
  net_premium: number
  outcome: 'OTM' | 'ITM'
  assigned: boolean
  strategy_pnl_period: number
  buy_hold_pnl_period: number
  predicted_prob_itm_hv: number | null
  predicted_prob_itm_mc: number | null
  vol_used_at_entry: number | null
  is_synthetic: boolean
}

export interface ModelCalibrationSummary {
  model_name: string
  brier_score: number | null
  log_loss: number | null
  sample_size: number
  calibration_bins: Array<{
    bin_label: string
    predicted_mean: number
    observed_rate: number
    count: number
  }>
}

export interface BacktestResponse {
  ticker: string
  mode_used: string
  is_synthetic: boolean
  total_trades: number
  trades_otm: number
  trades_itm: number
  exercise_rate_pct: number
  times_delivered: number
  avg_premium_per_share: number
  avg_premium_yield_pct: number
  cumulative_premiums_per_share: number
  cumulative_premiums_total: number
  cumulative_premium_yield_pct: number
  strategy_final_value: number
  buy_hold_final_value: number
  strategy_return_pct: number
  buy_hold_return_pct: number
  excess_return_pct: number
  trades: BacktestTradeItem[]
  equity_curve: Array<{
    date: string
    strategy_value: number
    buy_hold_value: number
    cumulative_premiums: number
    exercise_rate_running: number
  }>
  calibration: ModelCalibrationSummary[]
  meta: DataSourceMeta
}

export interface PortfolioPosition {
  id: number
  ticker: string
  asset_name: string
  quantity: number
  avg_price: number
  available_for_coverage: number
  max_contracts: number
  current_price: number | null
  market_value: number | null
  cost_basis: number
  unrealized_pnl: number | null
  unrealized_pnl_pct: number | null
  preservation_preference: PreservationPreference
  min_otm_probability: number
  min_premium_yield: number
  notes: string
  has_options: boolean
  options_count: number
  data_quality: DataQuality
  updated_at: string | null
}

export interface PortfolioResponse {
  positions: PortfolioPosition[]
  total_cost_basis: number
  total_market_value: number | null
  total_assets: number
  assets_with_options: number
  meta: DataSourceMeta
}

export interface CoveredCallTrade {
  id: number
  underlying: string
  option_symbol: string
  strike: number
  expiration_date: string
  open_date: string
  contracts: number
  contract_size: number
  premium_per_share: number
  fees: number
  gross_premium: number
  net_premium: number
  status: string
  close_date: string | null
  buyback_price_per_share: number | null
  exercise_style: string
  is_paper: boolean
  notes: string
  current_spot: number | null
  distance_to_strike_pct: number | null
}

export interface DashboardSummary {
  total_monitored_equity: number | null
  total_cost_basis: number
  registered_assets: number
  assets_with_live_data: number
  assets_with_options: number
  premiums_this_month: number
  avg_premium_yield_pct: number | null
  open_trades_count: number
  upcoming_expirations: CoveredCallTrade[]
  alerts: Array<{
    severity: 'INFO' | 'WARNING' | 'DANGER'
    category: string
    ticker: string
    option_symbol: string | null
    message: string
  }>
  recent_syncs: Array<{
    id: number
    source: string
    target: string
    status: string
    records_affected: number
    message: string
    created_at: string | null
  }>
  meta: DataSourceMeta
}

export interface RankedOpportunity {
  rank: number
  symbol: string
  underlying: string
  spot_price: number
  strike: number
  expiration_date: string
  business_days: number
  otm_distance_pct: number
  premium_used: number
  premium_source: string
  net_premium_per_share: number
  premium_yield_pct: number
  annualized_yield_pct: number
  prob_otm: number
  prob_itm: number
  prob_touch: number
  volatility_used: number
  volatility_source: string
  liquidity_score: number
  spread_pct: number | null
  volume: number | null
  open_interest: number | null
  exercise_style: string
  early_exercise_risk: string
  dividend_alert: string | null
  available_contracts: number
  estimated_total_premium: number
  attractiveness_index: number
  score_breakdown: Record<string, number>
  data_quality: DataQuality
  data_source: string
}

export interface RankingResponse {
  opportunities: RankedOpportunity[]
  total_evaluated: number
  filtered_out: number
  filters_applied: Record<string, unknown>
  weights_used: Record<string, number>
  methodology_explanation: string
  meta: DataSourceMeta
}
