"""Unit tests for volatility windows and Monte Carlo simulations."""

import math
from datetime import date, timedelta
import numpy as np
import pytest

from app.services.black_scholes import black_scholes_call
from app.services.monte_carlo import run_monte_carlo_bootstrap, run_monte_carlo_gbm
from app.services.volatility import (
    annualized_volatility,
    compute_log_returns,
    compute_rolling_volatility_series,
    compute_volatility_summary,
)


def test_volatility_summary_windows():
    rng = np.random.default_rng(7)
    daily_sigma = 0.30 / math.sqrt(252)
    rets = rng.normal(0.0, daily_sigma, size=280)
    closes = [30.0]
    for r in rets:
        closes.append(closes[-1] * math.exp(r))

    summary = compute_volatility_summary(closes)
    assert summary.hv_30 is not None
    assert summary.hv_60 is not None
    assert summary.hv_90 is not None
    assert summary.hv_180 is not None
    assert summary.hv_252 is not None
    assert 0.22 < summary.hv_252 < 0.38

    dates = [date.today() - timedelta(days=len(closes) - i) for i in range(len(closes))]
    series = compute_rolling_volatility_series(dates, closes, max_points=50)
    assert len(series) == 50
    assert series[-1].hv_252 is not None


def test_annualized_volatility_insufficient_data():
    rets = compute_log_returns([10.0, 10.2, 10.1])
    assert annualized_volatility(rets, 30) is None


def test_monte_carlo_gbm_matches_bs_probability():
    spot, strike, bdays, r, sigma = 38.0, 40.0, 21, 0.13, 0.30
    bs = black_scholes_call(spot, strike, bdays / 252, r, sigma)
    mc = run_monte_carlo_gbm(
        spot_price=spot,
        strike=strike,
        business_days=bdays,
        risk_free_rate=r,
        volatility=sigma,
        num_simulations=40000,
        seed=42,
    )
    assert math.isclose(mc.prob_itm + mc.prob_otm, 1.0, abs_tol=1e-6)
    assert mc.prob_touch >= mc.prob_itm
    assert abs(mc.prob_itm - bs.prob_itm_rn) < 0.02
    assert mc.percentiles["p5"] < mc.percentiles["p25"] < mc.percentiles["p50"] < mc.percentiles["p75"] < mc.percentiles["p95"]
    assert len(mc.histogram) == 40
    assert mc.meta.is_simulated is True


def test_monte_carlo_bootstrap_runs_and_preserves_stats():
    rng = np.random.default_rng(99)
    hist_rets = rng.normal(0.0003, 0.02, size=252)
    mc = run_monte_carlo_bootstrap(
        spot_price=36.0,
        strike=39.0,
        business_days=21,
        historical_log_returns=hist_rets,
        num_simulations=10000,
        seed=99,
    )
    assert mc.method == "bootstrap"
    assert math.isclose(mc.prob_itm + mc.prob_otm, 1.0, abs_tol=1e-6)
    assert mc.prob_touch >= mc.prob_itm
    assert 0.10 < mc.volatility_used < 0.50


def test_monte_carlo_bootstrap_rejects_short_history():
    with pytest.raises(ValueError):
        run_monte_carlo_bootstrap(36.0, 38.0, 21, [0.01] * 5)
