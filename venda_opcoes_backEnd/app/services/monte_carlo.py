"""Monte Carlo simulation engine: Geometric Brownian Motion (GBM) and Historical Bootstrap."""

from __future__ import annotations

import math
import numpy as np

from app.schemas.common import DataQuality, DataSourceMeta
from app.schemas.simulation import HistogramBin, MonteCarloResponse

TRADING_DAYS_YEAR = 252.0


def _build_histogram(
    terminal_prices: np.ndarray,
    strike: float,
    bins: int,
) -> list[HistogramBin]:
    p_low = float(np.percentile(terminal_prices, 0.5))
    p_high = float(np.percentile(terminal_prices, 99.5))
    if p_high <= p_low:
        p_low *= 0.9
        p_high *= 1.1

    counts, edges = np.histogram(terminal_prices, bins=bins, range=(p_low, p_high))
    total = float(terminal_prices.size)
    result: list[HistogramBin] = []
    for i, c in enumerate(counts):
        start = float(edges[i])
        end = float(edges[i + 1])
        mid = 0.5 * (start + end)
        result.append(
            HistogramBin(
                bin_start=round(start, 4),
                bin_end=round(end, 4),
                midpoint=round(mid, 4),
                count=int(c),
                density_pct=round((float(c) / total) * 100.0, 4),
                is_itm=mid > strike,
            )
        )
    return result


def _summarize_paths(
    paths: np.ndarray,
    spot_price: float,
    strike: float,
    business_days: int,
    risk_free_rate: float,
    volatility: float,
    volatility_source: str,
    method: str,
    method_label: str,
    histogram_bins: int,
    warnings: list[str] | None = None,
) -> MonteCarloResponse:
    """Compute distribution stats, ITM/OTM/touch probabilities, histogram, and sample paths."""
    terminal = paths[:, -1]
    max_reached = np.max(paths, axis=1)

    prob_itm = float(np.mean(terminal > strike))
    prob_otm = float(np.mean(terminal <= strike))
    prob_touch = float(np.mean(max_reached >= strike))

    pct_keys = [5, 10, 25, 50, 75, 90, 95]
    pct_values = np.percentile(terminal, pct_keys)
    percentiles = {f"p{k}": round(float(v), 4) for k, v in zip(pct_keys, pct_values)}

    histogram = _build_histogram(terminal, strike, histogram_bins)

    # Extract up to 20 sample trajectories for visualization
    n_sample = min(20, paths.shape[0])
    step_stride = max(1, business_days // 40)
    step_indices = list(range(0, paths.shape[1], step_stride))
    if step_indices[-1] != paths.shape[1] - 1:
        step_indices.append(paths.shape[1] - 1)

    sample_paths: list[dict[str, float]] = []
    for idx in step_indices:
        row: dict[str, float] = {"day": float(idx)}
        for p in range(n_sample):
            row[f"p{p}"] = round(float(paths[p, idx]), 4)
        row["strike"] = round(float(strike), 4)
        sample_paths.append(row)

    note = (
        "Simulação estatística estocástica — não representa certeza matemática nem "
        "garantia sobre o comportamento futuro do ativo."
    )

    return MonteCarloResponse(
        method=method,
        method_label=method_label,
        num_simulations=int(paths.shape[0]),
        business_days=business_days,
        spot_price=round(spot_price, 4),
        strike=round(strike, 4),
        volatility_used=round(volatility, 6),
        volatility_source=volatility_source,
        risk_free_rate=round(risk_free_rate, 6),
        prob_itm=round(prob_itm, 6),
        prob_otm=round(prob_otm, 6),
        prob_touch=round(prob_touch, 6),
        mean_terminal=round(float(np.mean(terminal)), 4),
        median_terminal=round(float(np.median(terminal)), 4),
        std_terminal=round(float(np.std(terminal, ddof=1)), 4),
        percentiles=percentiles,
        histogram=histogram,
        sample_paths=sample_paths,
        meta=DataSourceMeta(
            source=f"monte_carlo_{method}",
            quality=DataQuality.HISTORICAL if "historical" in volatility_source else DataQuality.MANUAL,
            is_simulated=True,
            disclaimer=note,
            warnings=warnings or [],
        ),
    )


def run_monte_carlo_gbm(
    spot_price: float,
    strike: float,
    business_days: int,
    risk_free_rate: float,
    volatility: float,
    volatility_source: str = "historical",
    dividend_yield: float = 0.0,
    discrete_dividends: list[tuple[float, int]] | None = None,
    num_simulations: int = 10000,
    seed: int | None = None,
    histogram_bins: int = 40,
) -> MonteCarloResponse:
    """Geometric Brownian Motion Monte Carlo with antithetic variates.

    Args:
        discrete_dividends: list of (amount_per_share, business_day_index)
    """
    if spot_price <= 0 or strike <= 0:
        raise ValueError("Spot e strike devem ser positivos.")
    if volatility <= 0:
        raise ValueError("Volatilidade deve ser positiva.")
    if business_days < 1:
        raise ValueError("business_days deve ser >= 1.")

    rng = np.random.default_rng(seed)
    dt = 1.0 / TRADING_DAYS_YEAR
    drift = (risk_free_rate - dividend_yield - 0.5 * volatility * volatility) * dt
    vol_step = volatility * math.sqrt(dt)

    # Antithetic variates reduce variance without adding bias
    half = (num_simulations + 1) // 2
    z_half = rng.standard_normal(size=(half, business_days))
    z = np.vstack([z_half, -z_half])[:num_simulations]

    paths = np.empty((num_simulations, business_days + 1), dtype=np.float64)
    paths[:, 0] = spot_price

    # Map discrete dividend drops onto exact business days
    div_map: dict[int, float] = {}
    if discrete_dividends:
        for amount, day_idx in discrete_dividends:
            if amount > 0 and 1 <= day_idx <= business_days:
                div_map[day_idx] = div_map.get(day_idx, 0.0) + amount

    if not div_map:
        log_steps = drift + vol_step * z
        log_cum = np.cumsum(log_steps, axis=1)
        paths[:, 1:] = spot_price * np.exp(log_cum)
    else:
        for t in range(1, business_days + 1):
            next_s = paths[:, t - 1] * np.exp(drift + vol_step * z[:, t - 1])
            drop = div_map.get(t, 0.0)
            if drop > 0:
                next_s = np.maximum(next_s - drop, 0.01)
            paths[:, t] = next_s

    warnings: list[str] = []
    if num_simulations < 10000:
        warnings.append("Recomendado utilizar pelo menos 10.000 simulações para estabilidade.")

    return _summarize_paths(
        paths=paths,
        spot_price=spot_price,
        strike=strike,
        business_days=business_days,
        risk_free_rate=risk_free_rate,
        volatility=volatility,
        volatility_source=volatility_source,
        method="gbm",
        method_label="Monte Carlo — Movimento Geométrico Browniano (GBM)",
        histogram_bins=histogram_bins,
        warnings=warnings,
    )


def run_monte_carlo_bootstrap(
    spot_price: float,
    strike: float,
    business_days: int,
    historical_log_returns: list[float] | np.ndarray,
    risk_free_rate: float = 0.0,
    discrete_dividends: list[tuple[float, int]] | None = None,
    num_simulations: int = 10000,
    seed: int | None = None,
    histogram_bins: int = 40,
) -> MonteCarloResponse:
    """Historical bootstrap Monte Carlo preserving empirical fat tails and skewness."""
    rets = np.asarray(historical_log_returns, dtype=np.float64)
    rets = rets[np.isfinite(rets)]
    if rets.size < 20:
        raise ValueError(
            "São necessários pelo menos 20 retornos históricos diários para o bootstrap."
        )

    rng = np.random.default_rng(seed)
    emp_vol = float(np.std(rets, ddof=1) * math.sqrt(TRADING_DAYS_YEAR))

    # Draw random daily returns with replacement
    sampled_indices = rng.integers(0, rets.size, size=(num_simulations, business_days))
    sampled_rets = rets[sampled_indices]

    paths = np.empty((num_simulations, business_days + 1), dtype=np.float64)
    paths[:, 0] = spot_price

    div_map: dict[int, float] = {}
    if discrete_dividends:
        for amount, day_idx in discrete_dividends:
            if amount > 0 and 1 <= day_idx <= business_days:
                div_map[day_idx] = div_map.get(day_idx, 0.0) + amount

    if not div_map:
        paths[:, 1:] = spot_price * np.exp(np.cumsum(sampled_rets, axis=1))
    else:
        for t in range(1, business_days + 1):
            next_s = paths[:, t - 1] * np.exp(sampled_rets[:, t - 1])
            drop = div_map.get(t, 0.0)
            if drop > 0:
                next_s = np.maximum(next_s - drop, 0.01)
            paths[:, t] = next_s

    warnings: list[str] = [
        f"Bootstrap empírico baseado em {rets.size} retornos diários observados (preserva caudas pesadas e assimetria)."
    ]

    return _summarize_paths(
        paths=paths,
        spot_price=spot_price,
        strike=strike,
        business_days=business_days,
        risk_free_rate=risk_free_rate,
        volatility=emp_vol,
        volatility_source=f"empirical_bootstrap_{rets.size}d",
        method="bootstrap",
        method_label="Monte Carlo — Bootstrap de Retornos Históricos",
        histogram_bins=histogram_bins,
        warnings=warnings,
    )
