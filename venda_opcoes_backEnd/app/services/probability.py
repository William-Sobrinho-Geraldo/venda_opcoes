"""Unified probability estimation comparing Black-Scholes, Historical, Monte Carlo, and Delta."""

from __future__ import annotations

import numpy as np

from app.schemas.common import DataQuality, DataSourceMeta
from app.schemas.simulation import (
    MethodProbabilityEstimate,
    ProbabilityRequest,
    ProbabilityResponse,
)
from app.services.black_scholes import (
    TRADING_DAYS_YEAR,
    black_scholes_call,
    implied_volatility_call,
    physical_probability_call,
)
from app.services.monte_carlo import run_monte_carlo_bootstrap, run_monte_carlo_gbm
from app.services.volatility import compute_log_returns, select_volatility_for_window

DELTA_EXPLANATION = (
    "O Delta de uma CALL é frequentemente usado como aproximação prática da probabilidade "
    "de terminar ITM sob medida neutra ao risco. Contudo, NÃO é uma probabilidade exata: "
    "ele representa a derivada do preço da opção em relação ao ativo-objeto (∂C/∂S), "
    "difere de N(d2) por um fator de volatilidade/tempo e desconsidera assimetrias empíricas, "
    "dividendos discretos e o prêmio de risco histórico. Compare sempre com Monte Carlo e "
    "modelos históricos."
)


def estimate_probabilities(
    req: ProbabilityRequest,
    historical_closes: list[float] | None = None,
) -> ProbabilityResponse:
    """Estimate ITM, OTM, and touch probabilities across independent methodologies."""
    time_years = req.business_days / TRADING_DAYS_YEAR
    otm_distance_pct = ((req.strike / req.spot_price) - 1.0) * 100.0

    # Prepare discrete dividends
    disc_divs_years: list[tuple[float, float]] = []
    disc_divs_days: list[tuple[float, int]] = []
    for d in req.discrete_dividends:
        if d.amount_per_share <= 0:
            continue
        days_ex = d.days_to_ex_date
        if days_ex is not None and 0 < days_ex <= req.business_days:
            disc_divs_years.append((d.amount_per_share, days_ex / TRADING_DAYS_YEAR))
            disc_divs_days.append((d.amount_per_share, days_ex))

    # Determine historical volatility (never confuse with implied volatility!)
    hv_val: float | None = None
    hv_window_used = req.volatility_window
    log_returns = np.array([], dtype=float)
    if historical_closes and len(historical_closes) >= 12:
        log_returns = compute_log_returns(historical_closes)
        hv_val, hv_window_used = select_volatility_for_window(
            historical_closes, req.volatility_window
        )

    vol_for_pricing = req.implied_volatility or req.volatility or hv_val
    warnings: list[str] = []

    if vol_for_pricing is None:
        raise ValueError(
            "Volatilidade não informada e sem histórico suficiente para calcular HV. "
            "Informe a volatilidade manualmente ou importe o histórico do ativo."
        )

    # Attempt to solve IV from market option price if provided
    solved_iv: float | None = None
    if req.market_option_price is not None and req.market_option_price > 0:
        solved_iv = implied_volatility_call(
            market_price=req.market_option_price,
            spot=req.spot_price,
            strike=req.strike,
            time_years=time_years,
            risk_free_rate=req.risk_free_rate,
            dividend_yield=req.dividend_yield,
            discrete_dividends=disc_divs_years,
        )
        if solved_iv is None:
            warnings.append(
                "Não foi possível extrair volatilidade implícita do preço informado "
                "(verifique se o prêmio está dentro dos limites de não-arbitragem)."
            )

    active_iv = req.implied_volatility or solved_iv
    bs_pricing_vol = active_iv if active_iv is not None else vol_for_pricing
    bs_pricing_source = (
        "implied_volatility_market"
        if req.implied_volatility is not None
        else ("implied_volatility_solved" if solved_iv is not None else f"historical_hv_{hv_window_used}")
    )

    bs = black_scholes_call(
        spot=req.spot_price,
        strike=req.strike,
        time_years=time_years,
        risk_free_rate=req.risk_free_rate,
        sigma=bs_pricing_vol,
        dividend_yield=req.dividend_yield,
        discrete_dividends=disc_divs_years,
    )

    estimates: list[MethodProbabilityEstimate] = []

    # 1. Black-Scholes with Implied Volatility (only when real IV exists)
    if active_iv is not None:
        bs_iv = black_scholes_call(
            spot=req.spot_price,
            strike=req.strike,
            time_years=time_years,
            risk_free_rate=req.risk_free_rate,
            sigma=active_iv,
            dividend_yield=req.dividend_yield,
            discrete_dividends=disc_divs_years,
        )
        estimates.append(
            MethodProbabilityEstimate(
                method_key="black_scholes_iv",
                method_label="Black-Scholes (Volatilidade Implícita)",
                volatility_used=round(active_iv, 6),
                volatility_source=bs_pricing_source,
                prob_itm=round(bs_iv.prob_itm_rn, 6),
                prob_otm=round(bs_iv.prob_otm_rn, 6),
                prob_touch=round(bs_iv.prob_touch_rn, 6),
                notes="Medida neutra ao risco N(d2) utilizando IV do mercado.",
            )
        )
    else:
        warnings.append(
            "Volatilidade implícita real indisponível: Black-Scholes está usando "
            f"{bs_pricing_source} apenas como referência (não confundir com IV de mercado)."
        )

    # 2. Historical Analytical Lognormal model (drift = 0 conservative, and risk-free drift)
    hist_vol_used = req.volatility if req.volatility is not None else hv_val
    if hist_vol_used is not None:
        hist_source = (
            "manual_volatility"
            if (req.volatility is not None and hv_val is None)
            else (
                "manual_volatility"
                if req.volatility is not None
                else f"historical_hv_{hv_window_used}d"
            )
        )
        p_itm_h, p_otm_h, p_touch_h = physical_probability_call(
            spot=req.spot_price,
            strike=req.strike,
            time_years=time_years,
            sigma=hist_vol_used,
            expected_annual_drift=0.0,
            dividend_yield=req.dividend_yield,
        )
        estimates.append(
            MethodProbabilityEstimate(
                method_key="historical_lognormal",
                method_label="Modelo Histórico Lognormal (drift 0%)",
                volatility_used=round(hist_vol_used, 6),
                volatility_source=hist_source,
                prob_itm=round(p_itm_h, 6),
                prob_otm=round(p_otm_h, 6),
                prob_touch=round(p_touch_h, 6),
                notes="Assume deriva neutra conservadora (0% a.a.) e volatilidade histórica/informada.",
            )
        )

    # 3. Monte Carlo GBM (risk-neutral)
    mc_gbm = run_monte_carlo_gbm(
        spot_price=req.spot_price,
        strike=req.strike,
        business_days=req.business_days,
        risk_free_rate=req.risk_free_rate,
        volatility=bs_pricing_vol,
        volatility_source=bs_pricing_source,
        dividend_yield=req.dividend_yield,
        discrete_dividends=disc_divs_days,
        num_simulations=req.num_simulations,
        seed=req.seed,
    )
    estimates.append(
        MethodProbabilityEstimate(
            method_key="monte_carlo_gbm",
            method_label=f"Monte Carlo GBM ({req.num_simulations:,} trajetórias)".replace(",", "."),
            volatility_used=round(bs_pricing_vol, 6),
            volatility_source=bs_pricing_source,
            prob_itm=mc_gbm.prob_itm,
            prob_otm=mc_gbm.prob_otm,
            prob_touch=mc_gbm.prob_touch,
            notes="Inclui probabilidade de barreira P(max(S_t) >= K) com dividendos discretos.",
        )
    )

    # 4. Monte Carlo Bootstrap (only if historical returns exist)
    if log_returns.size >= 20:
        mc_boot = run_monte_carlo_bootstrap(
            spot_price=req.spot_price,
            strike=req.strike,
            business_days=req.business_days,
            historical_log_returns=log_returns,
            risk_free_rate=req.risk_free_rate,
            discrete_dividends=disc_divs_days,
            num_simulations=req.num_simulations,
            seed=req.seed,
        )
        estimates.append(
            MethodProbabilityEstimate(
                method_key="monte_carlo_bootstrap",
                method_label="Monte Carlo Bootstrap Histórico",
                volatility_used=mc_boot.volatility_used,
                volatility_source=mc_boot.volatility_source,
                prob_itm=mc_boot.prob_itm,
                prob_otm=mc_boot.prob_otm,
                prob_touch=mc_boot.prob_touch,
                notes=f"Reamostragem com reposição de {log_returns.size} retornos reais.",
            )
        )

    # 5. Delta approximation (market delta if provided, otherwise BSM delta flagged as model)
    delta_val = req.option_delta if req.option_delta is not None else bs.delta
    delta_src = "market_option_delta" if req.option_delta is not None else f"bs_model_delta ({bs_pricing_source})"
    delta_prob_itm = float(min(max(abs(delta_val), 0.0), 1.0))
    estimates.append(
        MethodProbabilityEstimate(
            method_key="delta_approx",
            method_label="Aproximação pelo Delta (|Δ|)",
            volatility_used=active_iv if req.option_delta is None else None,
            volatility_source=delta_src,
            prob_itm=round(delta_prob_itm, 6),
            prob_otm=round(1.0 - delta_prob_itm, 6),
            prob_touch=None,
            notes="Aproximação de mercado (não é probabilidade exata nem mede toque de barreira).",
        )
    )

    greeks = {
        "delta": round(bs.delta, 6),
        "gamma": round(bs.gamma, 6),
        "theta_daily": round(bs.theta_daily, 6),
        "vega_per_1pct": round(bs.vega_per_1pct, 6),
        "rho_per_1pct": round(bs.rho_per_1pct, 6),
    }

    quality = DataQuality.HISTORICAL if historical_closes else DataQuality.MANUAL
    if req.implied_volatility is not None or req.option_delta is not None:
        quality = DataQuality.DELAYED

    return ProbabilityResponse(
        spot_price=round(req.spot_price, 4),
        strike=round(req.strike, 4),
        otm_distance_pct=round(otm_distance_pct, 4),
        business_days=req.business_days,
        time_years=round(time_years, 6),
        risk_free_rate=round(req.risk_free_rate, 6),
        theoretical_price=round(bs.price, 4),
        solved_iv=round(solved_iv, 6) if solved_iv is not None else None,
        greeks=greeks,
        estimates=estimates,
        delta_explanation=DELTA_EXPLANATION,
        meta=DataSourceMeta(
            source=bs_pricing_source,
            quality=quality,
            is_simulated=True,
            disclaimer=(
                "Estimativas probabilísticas dependem das hipóteses de cada modelo. "
                "Não representam certezas sobre o comportamento futuro do mercado."
            ),
            warnings=warnings,
        ),
    )
