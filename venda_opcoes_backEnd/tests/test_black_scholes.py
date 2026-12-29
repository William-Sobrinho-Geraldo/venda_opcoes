"""Unit tests for Black-Scholes-Merton pricing, Greeks, barrier touch, and IV solver."""

import math
import pytest

from app.services.black_scholes import (
    barrier_touch_probability,
    black_scholes_call,
    black_scholes_put,
    implied_volatility_call,
    physical_probability_call,
)


def test_call_price_and_put_call_parity():
    s, k, t, r, sigma, q = 38.0, 40.0, 30 / 252, 0.1325, 0.32, 0.02
    call = black_scholes_call(s, k, t, r, sigma, dividend_yield=q)
    put = black_scholes_put(s, k, t, r, sigma, dividend_yield=q)

    lhs = call.price - put.price
    rhs = s * math.exp(-q * t) - k * math.exp(-r * t)
    assert math.isclose(lhs, rhs, rel_tol=1e-6, abs_tol=1e-6)
    assert 0.0 < call.delta < 1.0
    assert call.gamma > 0.0
    assert call.theta_daily < 0.0
    assert call.vega_per_1pct > 0.0
    assert math.isclose(call.prob_itm_rn + call.prob_otm_rn, 1.0, abs_tol=1e-9)
    assert call.prob_touch_rn >= call.prob_itm_rn


def test_implied_volatility_round_trip():
    s, k, t, r, true_sigma = 36.5, 39.0, 21 / 252, 0.125, 0.34
    call = black_scholes_call(s, k, t, r, true_sigma)
    solved = implied_volatility_call(call.price, s, k, t, r)
    assert solved is not None
    assert math.isclose(solved, true_sigma, abs_tol=1e-5)


def test_implied_volatility_rejects_arbitrage_violation():
    assert implied_volatility_call(market_price=0.0, spot=35.0, strike=37.0, time_years=0.1, risk_free_rate=0.12) is None
    assert implied_volatility_call(market_price=40.0, spot=35.0, strike=37.0, time_years=0.1, risk_free_rate=0.12) is None


def test_discrete_dividend_reduces_call_value():
    s, k, t, r, sigma = 38.0, 38.0, 42 / 252, 0.13, 0.30
    no_div = black_scholes_call(s, k, t, r, sigma)
    with_div = black_scholes_call(s, k, t, r, sigma, discrete_dividends=[(1.20, 15 / 252)])
    assert with_div.price < no_div.price
    assert with_div.prob_itm_rn < no_div.prob_itm_rn


def test_barrier_touch_itm_is_one():
    assert barrier_touch_probability(40.0, 38.0, 0.1, 0.3, 0.1) == 1.0


def test_physical_probability_bounds():
    p_itm, p_otm, p_touch = physical_probability_call(36.0, 40.0, 21 / 252, 0.30, 0.0)
    assert 0.0 < p_itm < 0.5
    assert math.isclose(p_itm + p_otm, 1.0, abs_tol=1e-9)
    assert p_touch >= p_itm


def test_invalid_inputs_raise():
    with pytest.raises(ValueError):
        black_scholes_call(-10.0, 35.0, 0.1, 0.1, 0.3)
    with pytest.raises(ValueError):
        black_scholes_call(35.0, 35.0, 0.1, 0.1, 0.0)
