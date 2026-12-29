"""Historical volatility calculations using logarithmic returns (B3: 252 trading days)."""

from __future__ import annotations

import math
from datetime import date
import numpy as np
import pandas as pd

from app.schemas.assets import VolatilityPoint, VolatilityWindows

WINDOWS = (30, 60, 90, 180, 252)
ANNUALIZATION_FACTOR = 252


def compute_log_returns(closes: list[float] | pd.Series | np.ndarray) -> np.ndarray:
    """Compute daily logarithmic returns ln(P_t / P_{t-1})."""
    arr = np.asarray(closes, dtype=float)
    arr = arr[np.isfinite(arr) & (arr > 0)]
    if arr.size < 2:
        return np.array([], dtype=float)
    return np.diff(np.log(arr))


def annualized_volatility(log_returns: np.ndarray, window: int) -> float | None:
    """Compute annualized sample std dev over the trailing `window` log returns."""
    if log_returns.size < window or window < 2:
        return None
    sample = log_returns[-window:]
    std = float(np.std(sample, ddof=1))
    return float(std * math.sqrt(ANNUALIZATION_FACTOR))


def compute_volatility_summary(closes: list[float]) -> VolatilityWindows:
    """Compute HV for 30, 60, 90, 180, 252 trading days plus short-term realized vol."""
    log_rets = compute_log_returns(closes)
    return VolatilityWindows(
        hv_30=annualized_volatility(log_rets, 30),
        hv_60=annualized_volatility(log_rets, 60),
        hv_90=annualized_volatility(log_rets, 90),
        hv_180=annualized_volatility(log_rets, 180),
        hv_252=annualized_volatility(log_rets, 252),
        realized_10=annualized_volatility(log_rets, 10),
        realized_20=annualized_volatility(log_rets, 20),
        sample_size=int(log_rets.size),
        annualization_factor=ANNUALIZATION_FACTOR,
        method="log_returns_sample_std",
    )


def compute_rolling_volatility_series(
    dates: list[date],
    closes: list[float],
    max_points: int = 260,
) -> list[VolatilityPoint]:
    """Build rolling annualized volatility time series for charting."""
    if len(dates) < 31 or len(dates) != len(closes):
        return []

    df = pd.DataFrame({"trade_date": dates, "close": closes})
    df = df.dropna(subset=["close"]).sort_values("trade_date")
    df = df[df["close"] > 0].reset_index(drop=True)
    if len(df) < 31:
        return []

    df["log_ret"] = np.log(df["close"] / df["close"].shift(1))
    sqrt_252 = math.sqrt(ANNUALIZATION_FACTOR)

    for w in WINDOWS:
        df[f"hv_{w}"] = df["log_ret"].rolling(window=w, min_periods=w).std(ddof=1) * sqrt_252

    df = df.dropna(subset=["hv_30"])
    if max_points > 0 and len(df) > max_points:
        df = df.tail(max_points)

    points: list[VolatilityPoint] = []
    for row in df.itertuples(index=False):
        points.append(
            VolatilityPoint(
                trade_date=row.trade_date,
                hv_30=None if pd.isna(row.hv_30) else round(float(row.hv_30), 6),
                hv_60=None if pd.isna(row.hv_60) else round(float(row.hv_60), 6),
                hv_90=None if pd.isna(row.hv_90) else round(float(row.hv_90), 6),
                hv_180=None if pd.isna(row.hv_180) else round(float(row.hv_180), 6),
                hv_252=None if pd.isna(row.hv_252) else round(float(row.hv_252), 6),
            )
        )
    return points


def select_volatility_for_window(
    closes: list[float], requested_window: int
) -> tuple[float | None, int]:
    """Return annualized HV for the requested window, falling back to largest available."""
    log_rets = compute_log_returns(closes)
    if log_rets.size < 2:
        return None, 0

    hv = annualized_volatility(log_rets, requested_window)
    if hv is not None:
        return hv, requested_window

    for w in (252, 180, 90, 60, 30, 20, 10):
        if log_rets.size >= w:
            val = annualized_volatility(log_rets, w)
            if val is not None:
                return val, w

    return float(np.std(log_rets, ddof=1) * math.sqrt(ANNUALIZATION_FACTOR)), int(log_rets.size)
