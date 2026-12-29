"""Assets and price/volatility history routes."""

from __future__ import annotations

from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.entities import Asset, CorporateEvent, PortfolioPosition
from app.schemas.assets import (
    AssetCreateOrUpdate,
    AssetHistoryResponse,
    AssetSummary,
    CorporateEventOut,
    PriceBar,
)
from app.schemas.common import DataQuality, DataSourceMeta
from app.services.market_data import (
    count_history_rows,
    count_option_contracts,
    ensure_asset,
    get_historical_closes,
    get_price_history_bars,
    sync_ticker_from_provider,
)
from app.services.volatility import (
    annualized_volatility,
    compute_log_returns,
    compute_rolling_volatility_series,
    compute_volatility_summary,
)

router = APIRouter(prefix="/assets", tags=["Assets"])


def _build_asset_summary(db: Session, asset: Asset) -> AssetSummary:
    closes = get_historical_closes(db, asset.ticker)
    hv30 = annualized_volatility(compute_log_returns(closes), 30) if len(closes) >= 31 else None
    return AssetSummary(
        ticker=asset.ticker,
        name=asset.name,
        sector=asset.sector,
        currency=asset.currency,
        lot_size=asset.lot_size,
        current_price=asset.current_price,
        previous_close=asset.previous_close,
        change_pct=asset.change_pct,
        volume=asset.volume,
        quote_timestamp=asset.quote_timestamp,
        data_quality=DataQuality(asset.data_quality),
        data_source=asset.data_source,
        updated_at=asset.updated_at,
        history_rows=count_history_rows(db, asset.ticker),
        options_count=count_option_contracts(db, asset.ticker),
        latest_hv_30=round(hv30, 6) if hv30 is not None else None,
    )


@router.get("", response_model=list[AssetSummary], summary="Listar ativos cadastrados")
def list_assets(db: Session = Depends(get_db)) -> list[AssetSummary]:
    assets = list(db.scalars(select(Asset).order_by(Asset.ticker.asc())).all())
    return [_build_asset_summary(db, a) for a in assets]


@router.post("", response_model=AssetSummary, summary="Cadastrar ou atualizar ativo manualmente")
def upsert_asset(payload: AssetCreateOrUpdate, db: Session = Depends(get_db)) -> AssetSummary:
    asset = ensure_asset(db, payload.ticker, payload.name, payload.sector)
    if payload.name:
        asset.name = payload.name
    if payload.sector:
        asset.sector = payload.sector
    asset.lot_size = payload.lot_size
    if payload.current_price is not None:
        asset.current_price = payload.current_price
        asset.quote_timestamp = datetime.utcnow()
        asset.data_quality = DataQuality.MANUAL.value
        asset.data_source = "manual_input"
    pos = db.scalar(select(PortfolioPosition).where(PortfolioPosition.ticker == asset.ticker))
    if pos is None:
        db.add(PortfolioPosition(ticker=asset.ticker))
    db.commit()
    db.refresh(asset)
    return _build_asset_summary(db, asset)


@router.get(
    "/{ticker}/history",
    response_model=AssetHistoryResponse,
    summary="Histórico diário, dividendos e volatilidade histórica do ativo",
)
def get_asset_history(
    ticker: str,
    limit: int = Query(default=520, ge=30, le=2500),
    db: Session = Depends(get_db),
) -> AssetHistoryResponse:
    sym = ticker.upper().strip()
    asset = db.get(Asset, sym)
    if asset is None:
        raise HTTPException(status_code=404, detail=f"Ativo {sym} não encontrado.")

    bars_orm = get_price_history_bars(db, sym, limit=limit)
    bars = [PriceBar.model_validate(b) for b in bars_orm]
    dates = [b.trade_date for b in bars_orm]
    closes = [float(b.close) for b in bars_orm]

    vol_summary = compute_volatility_summary(closes)
    vol_series = compute_rolling_volatility_series(dates, closes, max_points=260)

    events_orm = list(
        db.scalars(
            select(CorporateEvent)
            .where(CorporateEvent.ticker == sym)
            .order_by(CorporateEvent.ex_date.desc())
            .limit(100)
        ).all()
    )
    events = [CorporateEventOut.model_validate(e) for e in events_orm]

    warnings: list[str] = []
    if not bars:
        warnings.append(
            f"Sem histórico diário carregado para {sym}. Sincronize com a brapi.dev ou importe COTAHIST/CSV."
        )

    return AssetHistoryResponse(
        ticker=sym,
        asset=_build_asset_summary(db, asset),
        bars=bars,
        events=events,
        volatility=vol_summary,
        volatility_series=vol_series,
        meta=DataSourceMeta(
            source=asset.data_source,
            quality=DataQuality(asset.data_quality),
            updated_at=asset.updated_at,
            warnings=warnings,
        ),
    )


@router.post(
    "/{ticker}/sync",
    summary="Sincronizar cotação, histórico, proventos e opções (brapi.dev com fallback Yahoo Finance)",
)
def sync_asset(
    ticker: str,
    range_period: str = Query(default="2y", pattern="^(6mo|1y|2y|5y|10y|max)$"),
    provider: str = Query(default="auto", pattern="^(auto|brapi|yahoo)$"),
    sync_options: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> dict:
    return sync_ticker_from_provider(
        db=db,
        ticker=ticker,
        provider_name=provider,
        range_period=range_period,
        sync_options=sync_options,
    )
