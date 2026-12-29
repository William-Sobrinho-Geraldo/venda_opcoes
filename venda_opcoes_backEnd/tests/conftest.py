"""Shared pytest fixtures using an isolated temporary SQLite database."""

from __future__ import annotations

import math
from datetime import date, timedelta
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import app
from app.models.entities import Asset, OptionContract, OptionQuoteHistory, PortfolioPosition, PriceHistory
from app.schemas.common import DataQuality


@pytest.fixture()
def test_db_session(tmp_path):
    db_file = tmp_path / "test_market.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def seeded_db(test_db_session):
    """Populate a deterministic test fixture for PETR4 (isolated test DB only)."""
    db = test_db_session
    rng = np.random.default_rng(123)
    n_days = 320
    start = date.today() - timedelta(days=int(n_days * 1.45))

    # Build business dates
    dates = []
    cur = start
    while len(dates) < n_days:
        if cur.weekday() < 5:
            dates.append(cur)
        cur += timedelta(days=1)

    prices = [34.0]
    for _ in range(n_days - 1):
        ret = float(rng.normal(0.0004, 0.018))
        prices.append(round(prices[-1] * math.exp(ret), 2))

    latest_spot = prices[-1]
    asset = Asset(
        ticker="PETR4",
        name="Petrobras PN",
        sector="Petróleo",
        current_price=latest_spot,
        previous_close=prices[-2],
        change_pct=round(((latest_spot / prices[-2]) - 1.0) * 100.0, 2),
        volume=42_000_000.0,
        data_quality=DataQuality.HISTORICAL.value,
        data_source="test_fixture",
    )
    db.add(asset)
    db.add(
        PortfolioPosition(
            ticker="PETR4",
            quantity=1000,
            avg_price=32.0,
            available_for_coverage=1000,
            preservation_preference="HIGH",
        )
    )

    for d, px in zip(dates, prices):
        db.add(
            PriceHistory(
                ticker="PETR4",
                trade_date=d,
                open=px * 0.995,
                high=px * 1.01,
                low=px * 0.99,
                close=px,
                volume=30_000_000.0,
                data_quality=DataQuality.HISTORICAL.value,
                data_source="test_fixture",
            )
        )

    exp_future = date.today() + timedelta(days=30)
    while exp_future.weekday() >= 5:
        exp_future += timedelta(days=1)

    for idx, pct in enumerate([0.02, 0.05, 0.08, 0.12]):
        k = round(latest_spot * (1.0 + pct), 2)
        bid = max(round(latest_spot * max(0.032 - idx * 0.008, 0.003), 2), 0.05)
        db.add(
            OptionContract(
                symbol=f"PETRA{int(k * 10)}",
                underlying="PETR4",
                option_type="CALL",
                exercise_style="EUROPEAN",
                strike=k,
                expiration_date=exp_future,
                contract_size=100,
                bid=bid,
                ask=round(bid + 0.03, 2),
                last_price=round(bid + 0.01, 2),
                volume=150000.0 - idx * 25000.0,
                open_interest=5000 - idx * 700,
                quote_date=date.today(),
                data_quality=DataQuality.DELAYED.value,
                data_source="test_fixture",
            )
        )

    # Historical option rows for realistic backtest test
    for i in range(60, n_days - 25, 21):
        entry_d = dates[i]
        exp_d = dates[min(i + 21, n_days - 1)]
        spot_e = prices[i]
        k = round(spot_e * 1.05, 2)
        db.add(
            OptionQuoteHistory(
                symbol=f"PETRH{i}",
                underlying="PETR4",
                trade_date=entry_d,
                option_type="CALL",
                exercise_style="EUROPEAN",
                strike=k,
                expiration_date=exp_d,
                close=round(spot_e * 0.018, 2),
                bid=round(spot_e * 0.017, 2),
                ask=round(spot_e * 0.020, 2),
                volume=80000.0,
                data_quality=DataQuality.HISTORICAL.value,
                data_source="test_fixture",
            )
        )

    db.commit()
    return db


@pytest.fixture()
def api_client(seeded_db):
    def _override_get_db():
        try:
            yield seeded_db
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
