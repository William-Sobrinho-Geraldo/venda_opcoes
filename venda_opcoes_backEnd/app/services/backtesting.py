"""Covered Call backtesting engine and statistical probability calibration (Brier Score).

Integrity rules:
- NEVER uses future prices, current premiums, or future volatility on past entry dates.
- Prefers real historical option quotes (`option_quote_history` from COTAHIST/CSV/brapi).
- When `synthetic_model` mode is requested (or selected by `auto` when option history
  does not exist), flags `is_synthetic=True` prominently and computes theoretical entry
  premiums strictly using rolling past log-return volatility available on `entry_date`.
- Brier Score calibration compares model-predicted P(ITM) at entry against realized
  outcome (1 if S_T > K else 0).
"""

from __future__ import annotations

import math
from datetime import date
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import OptionQuoteHistory, PriceHistory
from app.schemas.backtesting import (
    BacktestEquityPoint,
    BacktestRequest,
    BacktestResponse,
    BacktestTradeItem,
    CalibrationBin,
    ModelCalibrationSummary,
)
from app.schemas.common import DataQuality, DataSourceMeta
from app.services.black_scholes import (
    TRADING_DAYS_YEAR,
    black_scholes_call,
    physical_probability_call,
)
from app.services.volatility import compute_log_returns


def _compute_calibration(
    model_name: str,
    predictions: list[float],
    outcomes: list[int],
    n_bins: int = 5,
) -> ModelCalibrationSummary:
    if not predictions or len(predictions) != len(outcomes):
        return ModelCalibrationSummary(model_name=model_name, sample_size=0)

    p = np.clip(np.asarray(predictions, dtype=float), 1e-6, 1.0 - 1e-6)
    y = np.asarray(outcomes, dtype=float)

    brier = float(np.mean((p - y) ** 2))
    log_loss = float(-np.mean(y * np.log(p) + (1.0 - y) * np.log(1.0 - p)))

    edges = np.linspace(0.0, 1.0, n_bins + 1)
    bins: list[CalibrationBin] = []
    for i in range(n_bins):
        lo, hi = float(edges[i]), float(edges[i + 1])
        mask = (p >= lo) & (p <= hi if i == n_bins - 1 else p < hi)
        cnt = int(np.sum(mask))
        if cnt == 0:
            continue
        bins.append(
            CalibrationBin(
                bin_label=f"{int(lo * 100)}–{int(hi * 100)}%",
                predicted_mean=round(float(np.mean(p[mask])), 4),
                observed_rate=round(float(np.mean(y[mask])), 4),
                count=cnt,
            )
        )

    return ModelCalibrationSummary(
        model_name=model_name,
        brier_score=round(brier, 5),
        log_loss=round(log_loss, 5),
        sample_size=int(y.size),
        calibration_bins=bins,
    )


def _quick_mc_prob_itm(
    spot: float,
    strike: float,
    bdays: int,
    sigma: float,
    risk_free_rate: float,
    seed: int,
    n_sims: int = 4000,
) -> float:
    rng = np.random.default_rng(seed)
    dt = 1.0 / TRADING_DAYS_YEAR
    drift = (risk_free_rate - 0.5 * sigma * sigma) * dt
    vol_step = sigma * math.sqrt(dt)
    half = n_sims // 2
    z_half = rng.standard_normal(size=(half, bdays))
    z = np.vstack([z_half, -z_half])
    log_ret_total = np.sum(drift + vol_step * z, axis=1)
    term_prices = spot * np.exp(log_ret_total)
    return float(np.mean(term_prices > strike))


def run_covered_call_backtest(db: Session, req: BacktestRequest) -> BacktestResponse:
    """Execute a Covered Call backtest with strict no-look-ahead discipline."""
    ticker = req.ticker.upper().strip()
    warnings: list[str] = []

    price_q = select(PriceHistory).where(PriceHistory.ticker == ticker)
    if req.start_date is not None:
        price_q = price_q.where(PriceHistory.trade_date >= req.start_date)
    if req.end_date is not None:
        price_q = price_q.where(PriceHistory.trade_date <= req.end_date)
    price_q = price_q.order_by(PriceHistory.trade_date.asc())
    bars = list(db.scalars(price_q).all())

    if len(bars) < max(req.volatility_window + req.days_to_expiration + 2, 40):
        raise ValueError(
            f"Histórico insuficiente para backtesting de {ticker} "
            f"({len(bars)} pregões disponíveis; mínimo recomendado: "
            f"{req.volatility_window + req.days_to_expiration + 2})."
        )

    dates = [b.trade_date for b in bars]
    closes = [float(b.close) for b in bars]

    # Check available historical options data
    opt_q = select(OptionQuoteHistory).where(
        OptionQuoteHistory.underlying == ticker,
        OptionQuoteHistory.option_type == "CALL",
    )
    if req.start_date is not None:
        opt_q = opt_q.where(OptionQuoteHistory.trade_date >= req.start_date)
    if req.end_date is not None:
        opt_q = opt_q.where(OptionQuoteHistory.trade_date <= req.end_date)
    opt_rows = list(db.scalars(opt_q).all())

    options_by_date: dict[date, list[OptionQuoteHistory]] = {}
    for row in opt_rows:
        options_by_date.setdefault(row.trade_date, []).append(row)

    use_historical_opts = False
    if req.mode == "historical_options":
        if not options_by_date:
            raise ValueError(
                f"Não há histórico de opções importado para {ticker}. "
                "Importe arquivos B3 COTAHIST ou CSV de opções, ou selecione modo 'synthetic_model'."
            )
        use_historical_opts = True
    elif req.mode == "auto":
        use_historical_opts = len(options_by_date) >= 10
        if not use_historical_opts:
            warnings.append(
                f"Histórico real de opções insuficiente para {ticker} "
                f"({len(options_by_date)} pregões). Executando BACKTEST SINTÉTICO baseado "
                "exclusivamente na volatilidade histórica passada (sem look-ahead bias)."
            )
    else:
        warnings.append(
            "MODO SINTÉTICO: os prêmios históricos foram estimados via Black-Scholes "
            "com a volatilidade realizada passada na data de entrada (sem dados futuros). "
            "Não representa preços executáveis reais do livro da B3."
        )

    date_to_idx = {d: i for i, d in enumerate(dates)}
    shares = req.initial_shares
    start_idx = max(req.volatility_window, 20)

    initial_equity = shares * closes[start_idx]
    strategy_cash = 0.0
    strategy_shares = shares
    buy_hold_shares = shares

    trades: list[BacktestTradeItem] = []
    equity_curve: list[BacktestEquityPoint] = []
    hv_preds: list[float] = []
    mc_preds: list[float] = []
    bs_preds: list[float] = []
    outcomes_bin: list[int] = []

    cum_prem_per_share = 0.0
    cum_prem_total = 0.0
    times_delivered = 0
    trades_itm = 0
    trades_otm = 0

    idx = start_idx
    while idx < len(bars) - 2:
        entry_date = dates[idx]
        spot_entry = closes[idx]

        # Strictly past closes up to entry_date (NO look-ahead bias!)
        past_closes = closes[: idx + 1]
        past_rets = compute_log_returns(past_closes)
        if past_rets.size < req.volatility_window:
            idx += req.launch_frequency_days
            continue
        trailing_vol = float(
            np.std(past_rets[-req.volatility_window :], ddof=1) * math.sqrt(TRADING_DAYS_YEAR)
        )
        if trailing_vol <= 1e-4:
            idx += req.launch_frequency_days
            continue

        selected_sym = ""
        strike = 0.0
        premium = 0.0
        expiry_date: date | None = None
        expiry_idx: int | None = None
        is_trade_synthetic = not use_historical_opts

        if use_historical_opts:
            day_opts = options_by_date.get(entry_date, [])
            candidates: list[OptionQuoteHistory] = []
            for o in day_opts:
                if o.expiration_date <= entry_date:
                    continue
                if o.volume is not None and o.volume < req.min_volume:
                    continue
                # Must have a valid quote on entry date
                px = o.bid if (req.use_bid_price and o.bid and o.bid > 0) else o.close
                if px is None or px <= 0:
                    continue
                # Approximate target DTE range
                dte_cal = (o.expiration_date - entry_date).days
                target_cal = int(req.days_to_expiration * 1.45)
                if dte_cal < max(target_cal - 15, 4) or dte_cal > target_cal + 20:
                    continue
                if o.strike <= spot_entry:
                    continue
                candidates.append(o)

            if not candidates:
                idx += max(req.launch_frequency_days // 3, 1)
                continue

            target_strike = spot_entry * (1.0 + req.otm_distance_pct / 100.0)
            if req.selection_criterion == "highest_premium_in_range":
                eligible = [
                    o
                    for o in candidates
                    if o.strike >= spot_entry * (1.0 + max(req.otm_distance_pct - 2.0, 0.5) / 100.0)
                    and o.strike <= spot_entry * (1.0 + (req.otm_distance_pct + 4.0) / 100.0)
                ]
                pool = eligible if eligible else candidates
                chosen = max(
                    pool,
                    key=lambda o: (o.bid if (req.use_bid_price and o.bid and o.bid > 0) else o.close),
                )
            else:
                chosen = min(candidates, key=lambda o: abs(o.strike - target_strike))

            selected_sym = chosen.symbol
            strike = float(chosen.strike)
            premium = float(
                chosen.bid if (req.use_bid_price and chosen.bid and chosen.bid > 0) else chosen.close
            )
            expiry_date = chosen.expiration_date
            # Find nearest trading day <= expiry_date
            if expiry_date in date_to_idx:
                expiry_idx = date_to_idx[expiry_date]
            else:
                future_idxs = [i for i, d in enumerate(dates) if d <= expiry_date and i > idx]
                if not future_idxs or future_idxs[-1] == len(bars) - 1 and dates[-1] < expiry_date:
                    break
                expiry_idx = future_idxs[-1]
                expiry_date = dates[expiry_idx]
        else:
            expiry_idx = idx + req.days_to_expiration
            if expiry_idx >= len(bars):
                break
            expiry_date = dates[expiry_idx]
            strike = round(spot_entry * (1.0 + req.otm_distance_pct / 100.0), 2)
            t_years = req.days_to_expiration / TRADING_DAYS_YEAR
            bs_entry = black_scholes_call(
                spot=spot_entry,
                strike=strike,
                time_years=t_years,
                risk_free_rate=req.risk_free_rate,
                sigma=trailing_vol,
            )
            premium = bs_entry.price
            selected_sym = f"SINT_{ticker}_{strike:.2f}"

        bdays_trade = max(expiry_idx - idx, 1)
        t_years = bdays_trade / TRADING_DAYS_YEAR
        spot_expiry = closes[expiry_idx]
        otm_pct = ((strike / spot_entry) - 1.0) * 100.0

        # Entry-date predictions (using only information known on entry_date)
        bs_pred = black_scholes_call(
            spot=spot_entry,
            strike=strike,
            time_years=t_years,
            risk_free_rate=req.risk_free_rate,
            sigma=trailing_vol,
        ).prob_itm_rn
        hv_pred, _, _ = physical_probability_call(
            spot=spot_entry,
            strike=strike,
            time_years=t_years,
            sigma=trailing_vol,
            expected_annual_drift=0.0,
        )
        mc_pred = _quick_mc_prob_itm(
            spot=spot_entry,
            strike=strike,
            bdays=bdays_trade,
            sigma=trailing_vol,
            risk_free_rate=req.risk_free_rate,
            seed=1000 + idx,
        )

        gross_prem_total = premium * strategy_shares
        fees_total = req.brokerage_per_order + gross_prem_total * req.b3_emoluments_rate
        net_prem_total = gross_prem_total - fees_total
        net_prem_per_share = net_prem_total / strategy_shares

        assigned = spot_expiry > strike
        outcome_str = "ITM" if assigned else "OTM"

        prev_strat_val = strategy_shares * spot_entry + strategy_cash
        if assigned:
            # Delivered at strike; assume immediate repurchase at spot_expiry to keep strategy rolling
            exercise_fee = req.brokerage_per_order + (strike * strategy_shares) * req.b3_emoluments_rate
            period_pnl = (strike - spot_entry) * strategy_shares + net_prem_total - exercise_fee
            strategy_cash += period_pnl - (spot_expiry - spot_entry) * strategy_shares
            times_delivered += 1
            trades_itm += 1
            outcomes_bin.append(1)
        else:
            period_pnl = (spot_expiry - spot_entry) * strategy_shares + net_prem_total
            strategy_cash += net_prem_total
            trades_otm += 1
            outcomes_bin.append(0)

        if req.reinvest_premiums and strategy_cash >= spot_expiry:
            extra_shares = int(strategy_cash // spot_expiry)
            strategy_shares += extra_shares
            strategy_cash -= extra_shares * spot_expiry

        strat_equity = strategy_shares * spot_expiry + strategy_cash
        bh_equity = buy_hold_shares * spot_expiry
        bh_period_pnl = (spot_expiry - spot_entry) * buy_hold_shares

        cum_prem_per_share += net_prem_per_share
        cum_prem_total += net_prem_total

        bs_preds.append(bs_pred)
        hv_preds.append(hv_pred)
        mc_preds.append(mc_pred)

        trades.append(
            BacktestTradeItem(
                entry_date=entry_date,
                expiry_date=expiry_date,
                symbol=selected_sym,
                spot_entry=round(spot_entry, 2),
                spot_expiry=round(spot_expiry, 2),
                strike=round(strike, 2),
                otm_pct=round(otm_pct, 2),
                premium_received=round(premium, 4),
                fees=round(fees_total, 2),
                net_premium=round(net_prem_total, 2),
                outcome=outcome_str,
                assigned=assigned,
                strategy_pnl_period=round(strat_equity - prev_strat_val, 2),
                buy_hold_pnl_period=round(bh_period_pnl, 2),
                predicted_prob_itm_hv=round(hv_pred, 4),
                predicted_prob_itm_mc=round(mc_pred, 4),
                vol_used_at_entry=round(trailing_vol, 4),
                is_synthetic=is_trade_synthetic,
            )
        )

        total_so_far = trades_itm + trades_otm
        equity_curve.append(
            BacktestEquityPoint(
                date=expiry_date,
                strategy_value=round(strat_equity, 2),
                buy_hold_value=round(bh_equity, 2),
                cumulative_premiums=round(cum_prem_total, 2),
                exercise_rate_running=round((trades_itm / total_so_far) * 100.0, 2),
            )
        )

        idx = max(expiry_idx, idx + req.launch_frequency_days)

    total_trades = len(trades)
    if total_trades == 0:
        raise ValueError(
            f"Nenhuma operação gerada no backtest de {ticker} com os critérios selecionados."
        )

    final_strat = equity_curve[-1].strategy_value
    final_bh = equity_curve[-1].buy_hold_value
    strat_ret_pct = ((final_strat / initial_equity) - 1.0) * 100.0
    bh_ret_pct = ((final_bh / initial_equity) - 1.0) * 100.0
    cum_yield_pct = (cum_prem_total / initial_equity) * 100.0
    avg_prem = float(np.mean([t.premium_received for t in trades]))
    avg_prem_yield = float(np.mean([(t.premium_received / t.spot_entry) * 100.0 for t in trades]))

    calibration = [
        _compute_calibration("Black-Scholes (HV passada)", bs_preds, outcomes_bin),
        _compute_calibration("Lognormal Histórico (drift 0%)", hv_preds, outcomes_bin),
        _compute_calibration("Monte Carlo GBM (HV passada)", mc_preds, outcomes_bin),
    ]

    mode_used = "historical_options" if use_historical_opts else "synthetic_model"
    return BacktestResponse(
        ticker=ticker,
        mode_used=mode_used,
        is_synthetic=not use_historical_opts,
        total_trades=total_trades,
        trades_otm=trades_otm,
        trades_itm=trades_itm,
        exercise_rate_pct=round((trades_itm / total_trades) * 100.0, 2),
        times_delivered=times_delivered,
        avg_premium_per_share=round(avg_prem, 4),
        avg_premium_yield_pct=round(avg_prem_yield, 4),
        cumulative_premiums_per_share=round(cum_prem_per_share, 4),
        cumulative_premiums_total=round(cum_prem_total, 2),
        cumulative_premium_yield_pct=round(cum_yield_pct, 2),
        strategy_final_value=round(final_strat, 2),
        buy_hold_final_value=round(final_bh, 2),
        strategy_return_pct=round(strat_ret_pct, 2),
        buy_hold_return_pct=round(bh_ret_pct, 2),
        excess_return_pct=round(strat_ret_pct - bh_ret_pct, 2),
        trades=trades,
        equity_curve=equity_curve,
        calibration=calibration,
        meta=DataSourceMeta(
            source="option_quote_history" if use_historical_opts else "synthetic_bs_rolling_hv",
            quality=DataQuality.HISTORICAL,
            is_simulated=not use_historical_opts,
            disclaimer=(
                "Backtest utilizando cotações históricas reais de opções carregadas no banco."
                if use_historical_opts
                else "Backtest SINTÉTICO: prêmios calculados via Black-Scholes com volatilidade histórica passada (sem look-ahead bias)."
            ),
            warnings=warnings,
        ),
    )
