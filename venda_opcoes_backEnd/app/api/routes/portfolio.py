"""Portfolio and Covered Call trade journal routes."""

from __future__ import annotations

from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.entities import Asset, CoveredCallTrade, PortfolioPosition
from app.schemas.portfolio import (
    CoveredCallTradeCreate,
    CoveredCallTradeOut,
    CoveredCallTradeUpdate,
    PortfolioPositionUpsert,
    PortfolioResponse,
)
from app.services.dashboard import _to_trade_out, build_portfolio_response
from app.services.market_data import ensure_asset

router = APIRouter(prefix="/portfolio", tags=["Portfolio"])


@router.get("", response_model=PortfolioResponse, summary="Obter carteira cadastrada")
def get_portfolio(db: Session = Depends(get_db)) -> PortfolioResponse:
    return build_portfolio_response(db)


@router.post(
    "",
    response_model=PortfolioResponse,
    summary="Cadastrar ou atualizar posição na carteira",
)
def upsert_portfolio_position(
    payload: PortfolioPositionUpsert,
    db: Session = Depends(get_db),
) -> PortfolioResponse:
    sym = payload.ticker.upper().strip()
    if payload.available_for_coverage > payload.quantity:
        raise HTTPException(
            status_code=400,
            detail="A quantidade disponível para cobertura não pode superar a quantidade total.",
        )
    ensure_asset(db, sym)
    pos = db.scalar(select(PortfolioPosition).where(PortfolioPosition.ticker == sym))
    if pos is None:
        pos = PortfolioPosition(ticker=sym)
        db.add(pos)

    pos.quantity = payload.quantity
    pos.avg_price = payload.avg_price
    pos.available_for_coverage = payload.available_for_coverage
    pos.preservation_preference = payload.preservation_preference.value
    pos.min_otm_probability = payload.min_otm_probability
    pos.min_premium_yield = payload.min_premium_yield
    pos.notes = payload.notes
    db.commit()
    return build_portfolio_response(db)


@router.delete("/{ticker}", summary="Remover posição da carteira")
def delete_portfolio_position(ticker: str, db: Session = Depends(get_db)) -> dict:
    sym = ticker.upper().strip()
    pos = db.scalar(select(PortfolioPosition).where(PortfolioPosition.ticker == sym))
    if pos is None:
        raise HTTPException(status_code=404, detail=f"Posição {sym} não encontrada.")
    db.delete(pos)
    db.commit()
    return {"status": "DELETED", "ticker": sym}


@router.get("/trades", response_model=list[CoveredCallTradeOut], summary="Listar operações registradas")
def list_trades(db: Session = Depends(get_db)) -> list[CoveredCallTradeOut]:
    trades = list(
        db.scalars(select(CoveredCallTrade).order_by(CoveredCallTrade.expiration_date.asc())).all()
    )
    assets_map = {a.ticker: a for a in db.scalars(select(Asset)).all()}
    return [_to_trade_out(t, assets_map) for t in trades]


@router.post("/trades", response_model=CoveredCallTradeOut, summary="Registrar operação de Covered Call (análise/controle)")
def create_trade(
    payload: CoveredCallTradeCreate,
    db: Session = Depends(get_db),
) -> CoveredCallTradeOut:
    trade = CoveredCallTrade(
        underlying=payload.underlying.upper().strip(),
        option_symbol=payload.option_symbol.upper().strip(),
        strike=payload.strike,
        expiration_date=payload.expiration_date,
        open_date=payload.open_date or date.today(),
        contracts=payload.contracts,
        contract_size=payload.contract_size,
        premium_per_share=payload.premium_per_share,
        fees=payload.fees,
        exercise_style=payload.exercise_style.value,
        is_paper=payload.is_paper,
        notes=payload.notes,
        status="OPEN",
    )
    db.add(trade)
    db.commit()
    db.refresh(trade)
    assets_map = {a.ticker: a for a in db.scalars(select(Asset)).all()}
    return _to_trade_out(trade, assets_map)


@router.patch("/trades/{trade_id}", response_model=CoveredCallTradeOut, summary="Atualizar status de operação")
def update_trade(
    trade_id: int,
    payload: CoveredCallTradeUpdate,
    db: Session = Depends(get_db),
) -> CoveredCallTradeOut:
    trade = db.get(CoveredCallTrade, trade_id)
    if trade is None:
        raise HTTPException(status_code=404, detail="Operação não encontrada.")
    trade.status = payload.status
    if payload.close_date is not None:
        trade.close_date = payload.close_date
    if payload.buyback_price_per_share is not None:
        trade.buyback_price_per_share = payload.buyback_price_per_share
    if payload.notes is not None:
        trade.notes = payload.notes
    db.commit()
    db.refresh(trade)
    assets_map = {a.ticker: a for a in db.scalars(select(Asset)).all()}
    return _to_trade_out(trade, assets_map)
