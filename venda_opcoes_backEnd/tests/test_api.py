"""End-to-end API route tests."""

from datetime import date, timedelta


def test_health_and_assets_and_history(api_client):
    r = api_client.get("/")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    assets = api_client.get("/api/assets").json()
    assert len(assets) >= 1
    assert assets[0]["ticker"] == "PETR4"

    hist = api_client.get("/api/assets/PETR4/history")
    assert hist.status_code == 200
    data = hist.json()
    assert len(data["bars"]) >= 300
    assert data["volatility"]["hv_30"] is not None
    assert data["volatility"]["hv_252"] is not None


def test_options_chain_and_strikes_simulation(api_client):
    chain = api_client.get("/api/options/PETR4/chain")
    assert chain.status_code == 200
    c_data = chain.json()
    assert len(c_data["contracts"]) == 4

    strikes = api_client.post(
        "/api/simulation/strikes",
        json={"ticker": "PETR4", "contracts_quantity": 10},
    )
    assert strikes.status_code == 200
    s_data = strikes.json()
    assert s_data["mode"] == "REAL_CHAIN"
    assert len(s_data["rows"]) == 4
    assert s_data["rows"][0]["is_real_contract"] is True


def test_probability_and_monte_carlo_and_covered_call(api_client):
    prob = api_client.post(
        "/api/simulation/probability",
        json={
            "ticker": "PETR4",
            "spot_price": 38.0,
            "strike": 40.0,
            "business_days": 21,
            "risk_free_rate": 0.1325,
            "num_simulations": 5000,
            "seed": 10,
        },
    )
    assert prob.status_code == 200
    keys = {e["method_key"] for e in prob.json()["estimates"]}
    assert "historical_lognormal" in keys
    assert "monte_carlo_gbm" in keys
    assert "monte_carlo_bootstrap" in keys
    assert "delta_approx" in keys

    mc = api_client.post(
        "/api/simulation/monte-carlo",
        json={
            "ticker": "PETR4",
            "spot_price": 38.0,
            "strike": 40.0,
            "business_days": 21,
            "volatility": 0.30,
            "method": "bootstrap",
            "num_simulations": 5000,
            "seed": 10,
        },
    )
    assert mc.status_code == 200
    assert mc.json()["method"] == "bootstrap"

    cc = api_client.post(
        "/api/simulation/covered-call",
        json={
            "ticker": "PETR4",
            "spot_price": 38.0,
            "avg_acquisition_price": 34.0,
            "strike": 40.0,
            "business_days": 21,
            "premium_per_share": 0.85,
            "shares_quantity": 1000,
            "contracts_quantity": 10,
            "volatility": 0.30,
        },
    )
    assert cc.status_code == 200
    assert cc.json()["gross_premium"] == 850.0


def test_backtesting_historical_and_synthetic(api_client):
    bt_hist = api_client.post(
        "/api/backtesting/run",
        json={
            "ticker": "PETR4",
            "otm_distance_pct": 5.0,
            "days_to_expiration": 21,
            "launch_frequency_days": 21,
            "mode": "historical_options",
        },
    )
    assert bt_hist.status_code == 200
    d_hist = bt_hist.json()
    assert d_hist["mode_used"] == "historical_options"
    assert d_hist["is_synthetic"] is False
    assert d_hist["total_trades"] >= 5
    assert d_hist["calibration"][0]["brier_score"] is not None

    bt_syn = api_client.post(
        "/api/backtesting/run",
        json={
            "ticker": "PETR4",
            "otm_distance_pct": 5.0,
            "days_to_expiration": 21,
            "launch_frequency_days": 21,
            "mode": "synthetic_model",
        },
    )
    assert bt_syn.status_code == 200
    assert bt_syn.json()["is_synthetic"] is True


def test_portfolio_trades_ranking_and_dashboard(api_client):
    p = api_client.post(
        "/api/portfolio",
        json={
            "ticker": "BBSE3",
            "quantity": 500,
            "avg_price": 33.50,
            "available_for_coverage": 500,
            "preservation_preference": "HIGH",
            "min_otm_probability": 0.90,
            "min_premium_yield": 0.005,
        },
    )
    assert p.status_code == 200
    tickers = {pos["ticker"] for pos in p.json()["positions"]}
    assert "BBSE3" in tickers

    exp = (date.today() + timedelta(days=20)).isoformat()
    tr = api_client.post(
        "/api/portfolio/trades",
        json={
            "underlying": "PETR4",
            "option_symbol": "PETRA999",
            "strike": 40.0,
            "expiration_date": exp,
            "contracts": 5,
            "premium_per_share": 0.70,
        },
    )
    assert tr.status_code == 200
    assert tr.json()["gross_premium"] == 350.0

    rk = api_client.get("/api/opportunities/ranking?min_otm_probability=0.50&min_premium_yield_pct=0.0")
    assert rk.status_code == 200
    assert "opportunities" in rk.json()
    assert len(rk.json()["opportunities"]) >= 1

    dash = api_client.get("/api/dashboard/summary")
    assert dash.status_code == 200
    assert dash.json()["open_trades_count"] == 1


def test_upsert_deduplicates_duplicate_events_and_bars(seeded_db):
    from datetime import date
    from app.providers.base import CorporateEventRecord, PriceBarRecord
    from app.services.market_data import upsert_corporate_events, upsert_price_bars

    dup_events = [
        CorporateEventRecord(ticker="PETR4", event_type="JCP", ex_date=date(2026, 6, 1), amount=0.35048636, source="brapi.dev"),
        CorporateEventRecord(ticker="PETR4", event_type="JCP", ex_date=date(2026, 6, 1), amount=0.35048636, source="brapi.dev"),
    ]
    saved = upsert_corporate_events(seeded_db, dup_events)
    seeded_db.commit()
    assert saved == 1

    dup_bars = [
        PriceBarRecord(ticker="PETR4", trade_date=date(2026, 6, 2), open=35.0, high=36.0, low=34.5, close=35.5, source="brapi.dev"),
        PriceBarRecord(ticker="PETR4", trade_date=date(2026, 6, 2), open=35.0, high=36.1, low=34.5, close=35.8, source="brapi.dev"),
    ]
    saved_bars = upsert_price_bars(seeded_db, dup_bars)
    seeded_db.commit()
    assert saved_bars == 1

