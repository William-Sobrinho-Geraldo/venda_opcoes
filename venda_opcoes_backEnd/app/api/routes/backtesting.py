"""Backtesting and model calibration routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.backtesting import BacktestRequest, BacktestResponse
from app.services.backtesting import run_covered_call_backtest

router = APIRouter(prefix="/backtesting", tags=["Backtesting"])


@router.post(
    "/run",
    response_model=BacktestResponse,
    summary="Executar backtesting de Covered Call e calibração (Brier Score)",
)
def post_backtest_run(req: BacktestRequest, db: Session = Depends(get_db)) -> BacktestResponse:
    try:
        return run_covered_call_backtest(db, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
