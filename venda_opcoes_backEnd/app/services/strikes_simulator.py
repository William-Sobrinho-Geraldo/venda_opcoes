"""Multi-strike simulator comparing real chain strikes or explicit theoretical offsets."""

from __future__ import annotations

import math
from datetime import date
import numpy as np

from app.models.entities import OptionContract
from app.schemas.common import DataQuality, DataSourceMeta
from app.schemas.simulation import (
    StrikeRow,
    StrikesSimulationRequest,
    StrikesSimulationResponse,
)
from app.services.black_scholes import (
    TRADING_DAYS_YEAR,
    black_scholes_call,
    implied_volatility_call,
)
from app.services.volatility import select_volatility_for_window


def classify_exercise_risk(prob_itm: float) -> str:
    if prob_itm < 0.08:
        return "MUITO BAIXO"
    if prob_itm < 0.18:
        return "BAIXO"
    if prob_itm < 0.32:
        return "MODERADO"
    if prob_itm < 0.50:
        return "ALTO"
    return "MUITO ALTO"


def business_days_between(start: date, end: date) -> int:
    """Count Brazilian weekday business days between start and end (approximate B3 calendar)."""
    if end <= start:
        return 1
    return max(int(np.busday_count(start.isoformat(), end.isoformat())), 1)


def simulate_strikes(
    req: StrikesSimulationRequest,
    spot_price: float | None,
    historical_closes: list[float],
    real_contracts: list[OptionContract],
) -> StrikesSimulationResponse:
    """Compare strikes side-by-side.

    Strictly uses negotiated contracts when available. Only computes theoretical
    Black-Scholes strikes/premiums when `use_theoretical_if_missing=True`, clearly
    marking them as simulated so they are never mistaken for real market quotes.
    """
    ticker = req.ticker.upper()
    warnings: list[str] = []

    if spot_price is None or spot_price <= 0:
        return StrikesSimulationResponse(
            ticker=ticker,
            spot_price=None,
            expiration_date=req.expiration_date,
            business_days=req.business_days or 21,
            volatility_used=None,
            volatility_window=req.volatility_window,
            volatility_source="unavailable",
            mode="UNAVAILABLE",
            contracts_quantity=req.contracts_quantity,
            contract_size=req.contract_size,
            rows=[],
            meta=DataSourceMeta(
                source="none",
                quality=DataQuality.UNAVAILABLE,
                is_simulated=False,
                warnings=[
                    f"Cotação atual de {ticker} indisponível. Sincronize com a brapi.dev, "
                    "importe histórico/CSV ou informe o preço manualmente."
                ],
            ),
        )

    hv_val, hv_used_win = select_volatility_for_window(
        historical_closes, req.volatility_window
    )
    if hv_val is None:
        return StrikesSimulationResponse(
            ticker=ticker,
            spot_price=round(spot_price, 4),
            expiration_date=req.expiration_date,
            business_days=req.business_days or 21,
            volatility_used=None,
            volatility_window=req.volatility_window,
            volatility_source="unavailable",
            mode="UNAVAILABLE",
            contracts_quantity=req.contracts_quantity,
            contract_size=req.contract_size,
            rows=[],
            meta=DataSourceMeta(
                source="none",
                quality=DataQuality.UNAVAILABLE,
                is_simulated=False,
                warnings=[
                    f"Histórico insuficiente de {ticker} para calcular volatilidade histórica. "
                    "Importe o histórico de preços (mínimo 12 pregões)."
                ],
            ),
        )

    today = date.today()
    exp_date = req.expiration_date
    if exp_date is not None:
        bdays = business_days_between(today, exp_date)
    else:
        bdays = req.business_days or 21

    time_years = bdays / TRADING_DAYS_YEAR
    vol_source = f"historical_hv_{hv_used_win}d"

    # Pre-generate standard normal draws once for consistent cross-strike MC comparison
    rng = np.random.default_rng(42)
    n_sims = req.num_simulations
    dt = 1.0 / TRADING_DAYS_YEAR
    half = (n_sims + 1) // 2
    z_half = rng.standard_normal(size=(half, bdays))
    z_mat = np.vstack([z_half, -z_half])[:n_sims]

    def _mc_probs(sigma: float, strike: float) -> tuple[float, float, float]:
        drift = (req.risk_free_rate - req.dividend_yield - 0.5 * sigma * sigma) * dt
        vol_step = sigma * math.sqrt(dt)
        log_cum = np.cumsum(drift + vol_step * z_mat, axis=1)
        max_log = np.max(log_cum, axis=1)
        term_log = log_cum[:, -1]
        barrier = math.log(strike / spot_price)
        p_itm = float(np.mean(term_log > barrier))
        p_touch = 1.0 if barrier <= 0 else float(np.mean(max_log >= barrier))
        return p_itm, 1.0 - p_itm, p_touch

    # Case 1: Real chain contracts available
    calls = [
        c
        for c in real_contracts
        if c.option_type == "CALL" and c.strike >= spot_price * 0.99
    ]
    calls.sort(key=lambda c: c.strike)

    if calls:
        rows: list[StrikeRow] = []
        covered_shares = req.contracts_quantity * req.contract_size
        for c in calls:
            c_bdays = business_days_between(today, c.expiration_date)
            c_t = c_bdays / TRADING_DAYS_YEAR
            prem_used: float | None = None
            prem_source = "unavailable"
            if c.bid is not None and c.bid > 0:
                prem_used = c.bid
                prem_source = "bid"
            elif c.last_price is not None and c.last_price > 0:
                prem_used = c.last_price
                prem_source = "last_price"

            iv = c.implied_volatility
            if iv is None and prem_used is not None and prem_used > 0:
                iv = implied_volatility_call(
                    market_price=prem_used,
                    spot=spot_price,
                    strike=c.strike,
                    time_years=c_t,
                    risk_free_rate=req.risk_free_rate,
                    dividend_yield=req.dividend_yield,
                )

            sigma = iv if iv is not None else hv_val
            bs = black_scholes_call(
                spot=spot_price,
                strike=c.strike,
                time_years=c_t,
                risk_free_rate=req.risk_free_rate,
                sigma=sigma,
                dividend_yield=req.dividend_yield,
            )
            p_itm_mc, p_otm_mc, p_touch_mc = _mc_probs(sigma, c.strike)

            total_gross = prem_used * covered_shares if prem_used is not None else None
            prem_ret_pct = (prem_used / spot_price) * 100.0 if prem_used is not None else None
            ann_ret_pct = (
                (math.pow(1.0 + prem_used / spot_price, TRADING_DAYS_YEAR / c_bdays) - 1.0) * 100.0
                if prem_used is not None
                else None
            )

            rows.append(
                StrikeRow(
                    symbol=c.symbol,
                    strike=round(c.strike, 2),
                    otm_distance_pct=round(((c.strike / spot_price) - 1.0) * 100.0, 2),
                    premium_bid=round(c.bid, 4) if c.bid is not None else None,
                    premium_ask=round(c.ask, 4) if c.ask is not None else None,
                    premium_last=round(c.last_price, 4) if c.last_price is not None else None,
                    premium_used=round(prem_used, 4) if prem_used is not None else None,
                    premium_source=prem_source,
                    total_premium_gross=round(total_gross, 2) if total_gross is not None else None,
                    premium_return_pct=round(prem_ret_pct, 4) if prem_ret_pct is not None else None,
                    annualized_return_pct=round(ann_ret_pct, 2) if ann_ret_pct is not None else None,
                    implied_volatility=round(iv, 4) if iv is not None else None,
                    delta=round(c.delta if c.delta is not None else bs.delta, 4),
                    gamma=round(c.gamma if c.gamma is not None else bs.gamma, 4),
                    theta_daily=round(c.theta if c.theta is not None else bs.theta_daily, 4),
                    vega=round(c.vega if c.vega is not None else bs.vega_per_1pct, 4),
                    prob_itm=round(bs.prob_itm_rn, 4),
                    prob_otm=round(bs.prob_otm_rn, 4),
                    prob_touch=round(bs.prob_touch_rn, 4),
                    prob_itm_mc=round(p_itm_mc, 4),
                    prob_otm_mc=round(p_otm_mc, 4),
                    prob_touch_mc=round(p_touch_mc, 4),
                    prob_itm_delta=round(abs(c.delta if c.delta is not None else bs.delta), 4),
                    exercise_risk_label=classify_exercise_risk(bs.prob_itm_rn),
                    exercise_style=c.exercise_style,
                    is_real_contract=True,
                    is_simulated_premium=False,
                    open_interest=c.open_interest,
                    volume=c.volume,
                )
            )

        best_quality = calls[0].data_quality
        return StrikesSimulationResponse(
            ticker=ticker,
            spot_price=round(spot_price, 4),
            expiration_date=exp_date or calls[0].expiration_date,
            business_days=bdays,
            volatility_used=round(hv_val, 6),
            volatility_window=hv_used_win,
            volatility_source=vol_source,
            mode="REAL_CHAIN",
            contracts_quantity=req.contracts_quantity,
            contract_size=req.contract_size,
            rows=rows,
            meta=DataSourceMeta(
                source=calls[0].data_source,
                quality=DataQuality(best_quality),
                is_simulated=False,
                disclaimer=(
                    "Strikes e prêmios provenientes da cadeia de opções carregada no banco local. "
                    "Probabilidades estimadas por Black-Scholes e Monte Carlo."
                ),
                warnings=warnings,
            ),
        )

    # Case 2: No real chain loaded
    if not req.use_theoretical_if_missing:
        return StrikesSimulationResponse(
            ticker=ticker,
            spot_price=round(spot_price, 4),
            expiration_date=exp_date,
            business_days=bdays,
            volatility_used=round(hv_val, 6),
            volatility_window=hv_used_win,
            volatility_source=vol_source,
            mode="UNAVAILABLE",
            contracts_quantity=req.contracts_quantity,
            contract_size=req.contract_size,
            rows=[],
            meta=DataSourceMeta(
                source="none",
                quality=DataQuality.UNAVAILABLE,
                is_simulated=False,
                warnings=[
                    f"Nenhuma cadeia de opções real carregada para {ticker}. "
                    "Sincronize via brapi.dev, importe COTAHIST/CSV ou ative o modo teórico "
                    "para visualizar estimativas Black-Scholes (não representam cotações reais)."
                ],
            ),
        )

    # Explicit theoretical simulation (never disguised as real quotes!)
    warnings.append(
        "MODO TEÓRICO: não há cadeia real de opções carregada. Os strikes e prêmios abaixo "
        "são estimativas Black-Scholes baseadas na volatilidade histórica — NÃO são cotações reais da B3."
    )
    rows = []
    covered_shares = req.contracts_quantity * req.contract_size
    for offset in req.otm_offsets_pct:
        strike = round(spot_price * (1.0 + offset / 100.0), 2)
        bs = black_scholes_call(
            spot=spot_price,
            strike=strike,
            time_years=time_years,
            risk_free_rate=req.risk_free_rate,
            sigma=hv_val,
            dividend_yield=req.dividend_yield,
        )
        p_itm_mc, p_otm_mc, p_touch_mc = _mc_probs(hv_val, strike)
        prem_theo = bs.price
        total_gross = prem_theo * covered_shares
        prem_ret_pct = (prem_theo / spot_price) * 100.0
        ann_ret_pct = (math.pow(1.0 + prem_theo / spot_price, TRADING_DAYS_YEAR / bdays) - 1.0) * 100.0

        rows.append(
            StrikeRow(
                symbol=None,
                strike=strike,
                otm_distance_pct=round(((strike / spot_price) - 1.0) * 100.0, 2),
                premium_bid=None,
                premium_ask=None,
                premium_last=None,
                premium_used=round(prem_theo, 4),
                premium_source="theoretical_bs_hv",
                total_premium_gross=round(total_gross, 2),
                premium_return_pct=round(prem_ret_pct, 4),
                annualized_return_pct=round(ann_ret_pct, 2),
                implied_volatility=None,
                delta=round(bs.delta, 4),
                gamma=round(bs.gamma, 4),
                theta_daily=round(bs.theta_daily, 4),
                vega=round(bs.vega_per_1pct, 4),
                prob_itm=round(bs.prob_itm_rn, 4),
                prob_otm=round(bs.prob_otm_rn, 4),
                prob_touch=round(bs.prob_touch_rn, 4),
                prob_itm_mc=round(p_itm_mc, 4),
                prob_otm_mc=round(p_otm_mc, 4),
                prob_touch_mc=round(p_touch_mc, 4),
                prob_itm_delta=round(abs(bs.delta), 4),
                exercise_risk_label=classify_exercise_risk(bs.prob_itm_rn),
                exercise_style="EUROPEAN",
                is_real_contract=False,
                is_simulated_premium=True,
                open_interest=None,
                volume=None,
            )
        )

    return StrikesSimulationResponse(
        ticker=ticker,
        spot_price=round(spot_price, 4),
        expiration_date=exp_date,
        business_days=bdays,
        volatility_used=round(hv_val, 6),
        volatility_window=hv_used_win,
        volatility_source=vol_source,
        mode="THEORETICAL_NO_CHAIN",
        contracts_quantity=req.contracts_quantity,
        contract_size=req.contract_size,
        rows=rows,
        meta=DataSourceMeta(
            source="black_scholes_theoretical_hv",
            quality=DataQuality.HISTORICAL,
            is_simulated=True,
            disclaimer=(
                "Estimativas teóricas calculadas com Black-Scholes e volatilidade histórica. "
                "Não utilize estes prêmios como se fossem ofertas reais de compra (bid) no livro da B3."
            ),
            warnings=warnings,
        ),
    )
