"""Unit tests for Covered Call financial calculator and early exercise alerts."""

import math
import pytest

from app.schemas.common import ExerciseStyle
from app.schemas.simulation import CoveredCallRequest
from app.services.covered_call import calculate_covered_call, evaluate_early_exercise_risk


def test_covered_call_otm_and_itm_economics():
    req = CoveredCallRequest(
        ticker="PETR4",
        spot_price=38.00,
        avg_acquisition_price=35.00,
        strike=40.00,
        business_days=21,
        premium_per_share=0.80,
        shares_quantity=1000,
        contracts_quantity=10,
        contract_size=100,
        exercise_style=ExerciseStyle.EUROPEAN,
        risk_free_rate=0.1325,
        volatility=0.30,
        expected_dividends_per_share=0.50,
        brokerage_per_order=0.0,
        b3_emoluments_rate=0.0003,
        income_tax_rate=0.15,
    )
    res = calculate_covered_call(req)
    assert res.gross_premium == 800.0
    assert res.net_premium < 800.0
    assert res.covered_shares == 1000
    assert res.uncovered_shares == 0
    assert math.isclose(res.premium_return_on_spot_pct, (800.0 / 38000.0) * 100.0, rel_tol=1e-4)
    assert res.outcome_itm["stock_pnl_vs_spot"] == 2000.0
    assert res.outcome_itm["stock_pnl_vs_avg"] == 5000.0
    assert res.outcome_itm["combined_vs_avg_pretax"] > res.outcome_itm["stock_pnl_vs_avg"]
    assert res.early_exercise_alert.risk_level == "NONE"
    assert res.early_exercise_alert.applies is False
    assert len(res.buyback_scenarios) >= 5
    types = {s.scenario_type for s in res.buyback_scenarios}
    assert "PROFIT" in types
    assert "LOSS" in types


def test_covered_call_insufficient_shares_raises():
    req = CoveredCallRequest(
        ticker="PETR4",
        spot_price=38.0,
        avg_acquisition_price=35.0,
        strike=40.0,
        premium_per_share=0.80,
        shares_quantity=500,
        contracts_quantity=10,
    )
    with pytest.raises(ValueError, match="Cobertura insuficiente"):
        calculate_covered_call(req)


def test_early_exercise_alert_american_itm_before_ex_div():
    alert = evaluate_early_exercise_risk(
        spot_price=40.0,
        strike=38.0,
        premium_per_share=2.20,  # intrinsic=2.00, extrinsic=0.20
        exercise_style=ExerciseStyle.AMERICAN,
        expected_dividends_per_share=0.85,
        days_to_ex_dividend=4,
        business_days_to_expiry=21,
    )
    assert alert.applies is True
    assert alert.risk_level == "HIGH"
    assert math.isclose(alert.extrinsic_value, 0.20, abs_tol=1e-4)


def test_early_exercise_european_never_triggers():
    alert = evaluate_early_exercise_risk(
        spot_price=40.0,
        strike=38.0,
        premium_per_share=2.05,
        exercise_style=ExerciseStyle.EUROPEAN,
        expected_dividends_per_share=1.50,
        days_to_ex_dividend=2,
        business_days_to_expiry=15,
    )
    assert alert.applies is False
    assert alert.risk_level == "NONE"
