"""Black-Scholes-Merton pricing, Greeks, barrier touch probabilities, and IV solver.

Mathematical notes (B3 conventions: 252 business days / year):
- Forward-adjusted spot for discrete dividends inside option life:
    S_adj = max(S - sum(D_i * exp(-r * t_i)), 1e-6)
- With continuous dividend yield q:
    d1 = [ln(S_adj / K) + (r - q + 0.5 * sigma^2) * T] / (sigma * sqrt(T))
    d2 = d1 - sigma * sqrt(T)
- Call price:
    C = S_adj * exp(-q * T) * N(d1) - K * exp(-r * T) * N(d2)
- Risk-neutral probability of finishing ITM: P(S_T > K) = N(d2)
- Physical-measure (drift mu) probability of finishing ITM:
    d2_phys = [ln(S_adj / K) + (mu - 0.5 * sigma^2) * T] / (sigma * sqrt(T))
- One-touch barrier probability (reflection principle for geometric Brownian motion
  with log-drift m = mu - 0.5 * sigma^2, barrier H = K > S):
    b = ln(K / S)
    P(max_{0<=t<=T} S_t >= K) = N((-b + m*T)/(sigma*sqrt(T)))
                                + exp(2*m*b/sigma^2) * N((-b - m*T)/(sigma*sqrt(T)))
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from scipy.optimize import brentq
from scipy.stats import norm

TRADING_DAYS_YEAR = 252.0


@dataclass(frozen=True)
class BSResult:
    price: float
    d1: float
    d2: float
    delta: float
    gamma: float
    theta_annual: float
    theta_daily: float
    vega_unit: float
    vega_per_1pct: float
    rho_unit: float
    rho_per_1pct: float
    prob_itm_rn: float
    prob_otm_rn: float
    prob_touch_rn: float


def adjust_spot_for_discrete_dividends(
    spot: float,
    risk_free_rate: float,
    time_years: float,
    discrete_dividends: list[tuple[float, float]] | None = None,
) -> float:
    """Subtract present value of discrete dividends paid before expiration.

    Args:
        discrete_dividends: list of (amount_per_share, time_to_ex_years)
    """
    if not discrete_dividends:
        return max(spot, 1e-6)
    pv_divs = sum(
        amt * math.exp(-risk_free_rate * t_div)
        for amt, t_div in discrete_dividends
        if amt > 0 and 0.0 < t_div <= time_years
    )
    return max(spot - pv_divs, 1e-6)


def _compute_d1_d2(
    spot_adj: float,
    strike: float,
    time_years: float,
    risk_free_rate: float,
    sigma: float,
    dividend_yield: float = 0.0,
) -> tuple[float, float]:
    sqrt_t = math.sqrt(time_years)
    d1 = (
        math.log(spot_adj / strike)
        + (risk_free_rate - dividend_yield + 0.5 * sigma * sigma) * time_years
    ) / (sigma * sqrt_t)
    d2 = d1 - sigma * sqrt_t
    return d1, d2


def barrier_touch_probability(
    spot: float,
    strike: float,
    time_years: float,
    sigma: float,
    drift: float,
) -> float:
    """Analytical GBM probability that max_{0<=t<=T} S_t >= strike (for call barrier)."""
    if strike <= spot:
        return 1.0
    if time_years <= 0 or sigma <= 0:
        return 0.0

    b = math.log(strike / spot)
    m = drift - 0.5 * sigma * sigma
    denom = sigma * math.sqrt(time_years)

    term1 = float(norm.cdf((-b + m * time_years) / denom))
    exponent = (2.0 * m * b) / (sigma * sigma)
    # Guard against overflow in exp for very high drift / tiny sigma
    if exponent > 500:
        term2 = 0.0 if ((-b - m * time_years) / denom) < -30 else 1.0
    else:
        term2 = math.exp(exponent) * float(norm.cdf((-b - m * time_years) / denom))

    return float(min(max(term1 + term2, 0.0), 1.0))


def black_scholes_call(
    spot: float,
    strike: float,
    time_years: float,
    risk_free_rate: float,
    sigma: float,
    dividend_yield: float = 0.0,
    discrete_dividends: list[tuple[float, float]] | None = None,
) -> BSResult:
    """Price a European CALL and compute Greeks + risk-neutral probabilities."""
    if spot <= 0 or strike <= 0:
        raise ValueError("Spot e strike devem ser positivos.")
    if sigma <= 0:
        raise ValueError("Volatilidade (sigma) deve ser positiva.")

    if time_years <= 1e-8:
        intrinsic = max(spot - strike, 0.0)
        itm = 1.0 if spot > strike else 0.0
        touch = 1.0 if spot >= strike else 0.0
        return BSResult(
            price=intrinsic,
            d1=math.inf if spot > strike else -math.inf,
            d2=math.inf if spot > strike else -math.inf,
            delta=itm,
            gamma=0.0,
            theta_annual=0.0,
            theta_daily=0.0,
            vega_unit=0.0,
            vega_per_1pct=0.0,
            rho_unit=0.0,
            rho_per_1pct=0.0,
            prob_itm_rn=itm,
            prob_otm_rn=1.0 - itm,
            prob_touch_rn=touch,
        )

    s_adj = adjust_spot_for_discrete_dividends(
        spot, risk_free_rate, time_years, discrete_dividends
    )
    disc_q = math.exp(-dividend_yield * time_years)
    disc_r = math.exp(-risk_free_rate * time_years)
    sqrt_t = math.sqrt(time_years)

    d1, d2 = _compute_d1_d2(
        s_adj, strike, time_years, risk_free_rate, sigma, dividend_yield
    )
    nd1 = float(norm.cdf(d1))
    nd2 = float(norm.cdf(d2))
    pdf_d1 = float(norm.pdf(d1))

    price = max(s_adj * disc_q * nd1 - strike * disc_r * nd2, 0.0)
    delta = disc_q * nd1
    gamma = (disc_q * pdf_d1) / (s_adj * sigma * sqrt_t)
    theta_annual = (
        -(s_adj * disc_q * pdf_d1 * sigma) / (2.0 * sqrt_t)
        - risk_free_rate * strike * disc_r * nd2
        + dividend_yield * s_adj * disc_q * nd1
    )
    theta_daily = theta_annual / TRADING_DAYS_YEAR
    vega_unit = s_adj * disc_q * pdf_d1 * sqrt_t
    vega_per_1pct = vega_unit * 0.01
    rho_unit = strike * time_years * disc_r * nd2
    rho_per_1pct = rho_unit * 0.01

    prob_touch_rn = barrier_touch_probability(
        spot=s_adj,
        strike=strike,
        time_years=time_years,
        sigma=sigma,
        drift=risk_free_rate - dividend_yield,
    )

    return BSResult(
        price=float(price),
        d1=float(d1),
        d2=float(d2),
        delta=float(delta),
        gamma=float(gamma),
        theta_annual=float(theta_annual),
        theta_daily=float(theta_daily),
        vega_unit=float(vega_unit),
        vega_per_1pct=float(vega_per_1pct),
        rho_unit=float(rho_unit),
        rho_per_1pct=float(rho_per_1pct),
        prob_itm_rn=float(nd2),
        prob_otm_rn=float(1.0 - nd2),
        prob_touch_rn=prob_touch_rn,
    )


def black_scholes_put(
    spot: float,
    strike: float,
    time_years: float,
    risk_free_rate: float,
    sigma: float,
    dividend_yield: float = 0.0,
    discrete_dividends: list[tuple[float, float]] | None = None,
) -> BSResult:
    """Price a European PUT via put-call parity helpers."""
    call = black_scholes_call(
        spot, strike, time_years, risk_free_rate, sigma, dividend_yield, discrete_dividends
    )
    if time_years <= 1e-8:
        intrinsic = max(strike - spot, 0.0)
        itm = 1.0 if spot < strike else 0.0
        return BSResult(
            price=intrinsic,
            d1=call.d1,
            d2=call.d2,
            delta=-itm,
            gamma=0.0,
            theta_annual=0.0,
            theta_daily=0.0,
            vega_unit=0.0,
            vega_per_1pct=0.0,
            rho_unit=0.0,
            rho_per_1pct=0.0,
            prob_itm_rn=itm,
            prob_otm_rn=1.0 - itm,
            prob_touch_rn=1.0 if spot <= strike else 0.0,
        )

    s_adj = adjust_spot_for_discrete_dividends(
        spot, risk_free_rate, time_years, discrete_dividends
    )
    disc_q = math.exp(-dividend_yield * time_years)
    disc_r = math.exp(-risk_free_rate * time_years)
    price = max(call.price - s_adj * disc_q + strike * disc_r, 0.0)
    delta = call.delta - disc_q
    theta_annual = (
        call.theta_annual
        + risk_free_rate * strike * disc_r
        - dividend_yield * s_adj * disc_q
    )
    rho_unit = -strike * time_years * disc_r * float(norm.cdf(-call.d2))
    prob_itm = float(norm.cdf(-call.d2))
    return BSResult(
        price=float(price),
        d1=call.d1,
        d2=call.d2,
        delta=float(delta),
        gamma=call.gamma,
        theta_annual=float(theta_annual),
        theta_daily=float(theta_annual / TRADING_DAYS_YEAR),
        vega_unit=call.vega_unit,
        vega_per_1pct=call.vega_per_1pct,
        rho_unit=float(rho_unit),
        rho_per_1pct=float(rho_unit * 0.01),
        prob_itm_rn=prob_itm,
        prob_otm_rn=float(1.0 - prob_itm),
        prob_touch_rn=1.0 if spot <= strike else 0.0,
    )


def implied_volatility_call(
    market_price: float,
    spot: float,
    strike: float,
    time_years: float,
    risk_free_rate: float,
    dividend_yield: float = 0.0,
    discrete_dividends: list[tuple[float, float]] | None = None,
    min_vol: float = 1e-4,
    max_vol: float = 5.0,
) -> float | None:
    """Solve Black-Scholes implied volatility for a European call using Brent's method.

    Returns None if market_price violates no-arbitrage bounds or solver fails.
    """
    if market_price <= 0 or time_years <= 1e-8 or spot <= 0 or strike <= 0:
        return None

    s_adj = adjust_spot_for_discrete_dividends(
        spot, risk_free_rate, time_years, discrete_dividends
    )
    disc_q = math.exp(-dividend_yield * time_years)
    disc_r = math.exp(-risk_free_rate * time_years)

    lower_bound = max(s_adj * disc_q - strike * disc_r, 0.0)
    upper_bound = s_adj * disc_q

    if market_price < lower_bound - 1e-6 or market_price > upper_bound + 1e-6:
        return None
    if market_price <= lower_bound + 1e-8:
        return None

    def objective(sigma: float) -> float:
        return (
            black_scholes_call(
                spot=spot,
                strike=strike,
                time_years=time_years,
                risk_free_rate=risk_free_rate,
                sigma=sigma,
                dividend_yield=dividend_yield,
                discrete_dividends=discrete_dividends,
            ).price
            - market_price
        )

    try:
        f_low = objective(min_vol)
        f_high = objective(max_vol)
        if f_low * f_high > 0:
            return None
        iv = brentq(objective, min_vol, max_vol, xtol=1e-7, maxiter=150)
        return float(iv)
    except (ValueError, RuntimeError):
        return None


def physical_probability_call(
    spot: float,
    strike: float,
    time_years: float,
    sigma: float,
    expected_annual_drift: float = 0.0,
    dividend_yield: float = 0.0,
) -> tuple[float, float, float]:
    """Lognormal analytical probability under a physical (real-world) drift assumption.

    Returns:
        (prob_itm, prob_otm, prob_touch)
    """
    if time_years <= 1e-8 or sigma <= 0:
        itm = 1.0 if spot > strike else 0.0
        touch = 1.0 if spot >= strike else 0.0
        return itm, 1.0 - itm, touch

    mu_net = expected_annual_drift - dividend_yield
    d2 = (math.log(spot / strike) + (mu_net - 0.5 * sigma * sigma) * time_years) / (
        sigma * math.sqrt(time_years)
    )
    prob_itm = float(norm.cdf(d2))
    prob_touch = barrier_touch_probability(
        spot=spot,
        strike=strike,
        time_years=time_years,
        sigma=sigma,
        drift=mu_net,
    )
    return prob_itm, float(1.0 - prob_itm), prob_touch
