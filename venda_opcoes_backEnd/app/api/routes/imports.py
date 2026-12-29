"""Data import routes: B3 COTAHIST ZIP/TXT, CSV uploads, and bulk brapi.dev sync."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.entities import Asset, DataSyncLog
from app.providers.csv_importer import (
    parse_dividends_csv,
    parse_options_chain_csv,
    parse_price_history_csv,
)
from app.services.market_data import (
    import_cotahist_file,
    sync_ticker_from_provider,
    upsert_corporate_events,
    upsert_option_contracts,
    upsert_option_history,
    upsert_price_bars,
)

router = APIRouter(prefix="/imports", tags=["Data Imports"])


@router.post("/cotahist", summary="Importar arquivo oficial B3 COTAHIST (.TXT ou .ZIP)")
async def upload_cotahist(
    file: UploadFile = File(...),
    tickers: str | None = Form(default=None, description="Filtrar tickers (ex.: PETR4,BBSE3)"),
    db: Session = Depends(get_db),
) -> dict:
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Arquivo vazio.")
    target_list = [t.strip().upper() for t in tickers.split(",") if t.strip()] if tickers else None
    return import_cotahist_file(
        db=db,
        content=content,
        filename=file.filename or "COTAHIST.TXT",
        target_tickers=target_list,
    )


@router.post("/csv/prices", summary="Importar histórico diário de preços via CSV")
async def upload_prices_csv(
    ticker: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> dict:
    content = await file.read()
    try:
        bars = parse_price_history_csv(content, ticker=ticker, source=f"csv:{file.filename}")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    saved = upsert_price_bars(db, bars)
    db.add(
        DataSyncLog(
            source=f"csv_prices:{file.filename}",
            target=ticker.upper(),
            status="SUCCESS" if saved > 0 else "ERROR",
            records_affected=saved,
        )
    )
    db.commit()
    return {"ticker": ticker.upper(), "bars_imported": saved}


@router.post("/csv/options", summary="Importar cadeia ou histórico de opções via CSV")
async def upload_options_csv(
    ticker: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> dict:
    content = await file.read()
    try:
        contracts, history_rows = parse_options_chain_csv(
            content, underlying=ticker, source=f"csv:{file.filename}"
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    snap_saved = upsert_option_contracts(db, contracts)
    hist_saved = upsert_option_history(db, history_rows)
    db.add(
        DataSyncLog(
            source=f"csv_options:{file.filename}",
            target=ticker.upper(),
            status="SUCCESS" if (snap_saved > 0 or hist_saved > 0) else "ERROR",
            records_affected=snap_saved + hist_saved,
        )
    )
    db.commit()
    return {
        "ticker": ticker.upper(),
        "contracts_imported": snap_saved,
        "history_rows_imported": hist_saved,
    }


@router.post("/csv/dividends", summary="Importar dividendos e JCP via CSV")
async def upload_dividends_csv(
    ticker: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> dict:
    content = await file.read()
    try:
        events = parse_dividends_csv(content, ticker=ticker, source=f"csv:{file.filename}")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    saved = upsert_corporate_events(db, events)
    db.commit()
    return {"ticker": ticker.upper(), "events_imported": saved}


@router.post("/sync-all", summary="Sincronizar todos os ativos cadastrados (brapi.dev + fallback Yahoo Finance)")
def sync_all_assets(
    provider: str = "auto",
    range_period: str = "2y",
    db: Session = Depends(get_db),
) -> dict:
    tickers = list(db.scalars(select(Asset.ticker).order_by(Asset.ticker.asc())).all())
    results = [
        sync_ticker_from_provider(
            db,
            t,
            provider_name=provider,
            range_period=range_period,
            sync_options=True,
        )
        for t in tickers
    ]
    return {"total": len(results), "results": results}
