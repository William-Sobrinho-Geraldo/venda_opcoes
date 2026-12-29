"""Market data persistence, provider orchestration, and initial seed service."""

from __future__ import annotations

import logging
from datetime import date, datetime
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import (
    Asset,
    CorporateEvent,
    DataSyncLog,
    OptionContract,
    OptionQuoteHistory,
    PortfolioPosition,
    PriceHistory,
)
from app.providers.base import (
    CorporateEventRecord,
    MarketDataProvider,
    OptionContractRecord,
    OptionHistoryRecord,
    PriceBarRecord,
    QuoteRecord,
)
from app.providers.brapi_provider import BrapiProvider
from app.providers.cotahist_parser import parse_cotahist_bytes
from app.providers.yahoo_provider import YahooFinanceProvider
from app.schemas.common import DataQuality

logger = logging.getLogger(__name__)

# Metadata only (NO fabricated prices or premiums!)
INITIAL_ASSET_METADATA: dict[str, tuple[str, str]] = {
    "PETR4": ("Petrobras PN", "Petróleo, Gás e Biocombustíveis"),
    "BBSE3": ("BB Seguridade ON", "Seguros e Previdência"),
    "ABCB4": ("Banco ABC Brasil PN", "Bancos"),
    "ITSA4": ("Itaúsa PN", "Holdings Diversificadas"),
    "TAEE3": ("Taesa ON", "Energia Elétrica"),
    "CPFE3": ("CPFL Energia ON", "Energia Elétrica"),
    "TIMS3": ("TIM ON", "Telecomunicações"),
}


def seed_initial_assets(db: Session) -> None:
    """Register the requested B3 tickers with UNAVAILABLE quote status (no fake prices)."""
    for ticker in settings.initial_tickers:
        asset = db.get(Asset, ticker)
        if asset is None:
            name, sector = INITIAL_ASSET_METADATA.get(ticker, (ticker, ""))
            asset = Asset(
                ticker=ticker,
                name=name,
                sector=sector,
                currency="BRL",
                lot_size=100,
                current_price=None,
                data_quality=DataQuality.UNAVAILABLE.value,
                data_source="none",
            )
            db.add(asset)
            db.flush()

        pos = db.scalar(
            select(PortfolioPosition).where(PortfolioPosition.ticker == ticker)
        )
        if pos is None:
            db.add(
                PortfolioPosition(
                    ticker=ticker,
                    quantity=0,
                    avg_price=0.0,
                    available_for_coverage=0,
                    preservation_preference="HIGH",
                    min_otm_probability=0.90,
                    min_premium_yield=0.005,
                    notes="",
                )
            )
    db.commit()


def ensure_asset(db: Session, ticker: str, name: str = "", sector: str = "") -> Asset:
    sym = ticker.upper().strip()
    asset = db.get(Asset, sym)
    if asset is None:
        meta_name, meta_sector = INITIAL_ASSET_METADATA.get(sym, (name or sym, sector))
        asset = Asset(
            ticker=sym,
            name=name or meta_name,
            sector=sector or meta_sector,
            data_quality=DataQuality.UNAVAILABLE.value,
            data_source="none",
        )
        db.add(asset)
        db.flush()
    return asset


def upsert_quote(db: Session, rec: QuoteRecord) -> Asset:
    asset = ensure_asset(db, rec.ticker, rec.name, rec.sector)
    if rec.name:
        asset.name = rec.name
    if rec.sector:
        asset.sector = rec.sector
    if rec.current_price is not None:
        asset.current_price = rec.current_price
    if rec.previous_close is not None:
        asset.previous_close = rec.previous_close
    if rec.change_pct is not None:
        asset.change_pct = rec.change_pct
    if rec.volume is not None:
        asset.volume = rec.volume
    asset.quote_timestamp = rec.quote_timestamp or datetime.utcnow()
    asset.data_quality = rec.quality.value
    asset.data_source = rec.source
    asset.updated_at = datetime.utcnow()
    return asset


def upsert_price_bars(db: Session, bars: list[PriceBarRecord]) -> int:
    if not bars:
        return 0
    # Deduplicate inside the batch (keeps last bar per ticker+trade_date)
    deduped: dict[tuple[str, date], PriceBarRecord] = {}
    for bar in bars:
        deduped[(bar.ticker.upper().strip(), bar.trade_date)] = bar

    count = 0
    tickers_seen: dict[str, PriceBarRecord] = {}
    for (tkr, t_date), bar in deduped.items():
        ensure_asset(db, tkr)
        existing = db.scalar(
            select(PriceHistory).where(
                PriceHistory.ticker == tkr,
                PriceHistory.trade_date == t_date,
            )
        )
        if existing is None:
            db.add(
                PriceHistory(
                    ticker=tkr,
                    trade_date=t_date,
                    open=bar.open,
                    high=bar.high,
                    low=bar.low,
                    close=bar.close,
                    adjusted_close=bar.adjusted_close,
                    volume=bar.volume,
                    trades_count=bar.trades_count,
                    data_quality=bar.quality.value,
                    data_source=bar.source,
                )
            )
        else:
            existing.open = bar.open
            existing.high = bar.high
            existing.low = bar.low
            existing.close = bar.close
            existing.adjusted_close = bar.adjusted_close
            existing.volume = bar.volume
            existing.trades_count = bar.trades_count
            existing.data_quality = bar.quality.value
            existing.data_source = bar.source
        count += 1
        prev_latest = tickers_seen.get(tkr)
        if prev_latest is None or t_date > prev_latest.trade_date:
            tickers_seen[tkr] = bar

    # If an asset has no live quote yet, update spot from latest historical close (tagged HISTORICAL)
    for tkr, latest_bar in tickers_seen.items():
        asset = db.get(Asset, tkr)
        if asset is not None and (
            asset.current_price is None or asset.data_quality in ("UNAVAILABLE", "HISTORICAL")
        ):
            asset.current_price = latest_bar.close
            asset.volume = latest_bar.volume
            asset.quote_timestamp = datetime.combine(latest_bar.trade_date, datetime.min.time())
            asset.data_quality = latest_bar.quality.value
            asset.data_source = latest_bar.source
            asset.updated_at = datetime.utcnow()

    return count


def upsert_corporate_events(db: Session, events: list[CorporateEventRecord]) -> int:
    if not events:
        return 0
    # Deduplicate inside the same batch (brapi.dev sometimes sends duplicate JCP/DIVIDEND rows)
    seen_keys: set[tuple[str, str, date, float]] = set()
    count = 0
    for ev in events:
        tkr = ev.ticker.upper().strip()
        rounded_amount = round(float(ev.amount), 8)
        key = (tkr, ev.event_type, ev.ex_date, rounded_amount)
        if key in seen_keys:
            continue
        seen_keys.add(key)

        ensure_asset(db, tkr)
        existing = db.scalar(
            select(CorporateEvent).where(
                CorporateEvent.ticker == tkr,
                CorporateEvent.event_type == ev.event_type,
                CorporateEvent.ex_date == ev.ex_date,
                CorporateEvent.amount == ev.amount,
            )
        )
        if existing is None:
            # Also check exact rounded match to avoid float precision duplicates
            existing_near = db.scalar(
                select(CorporateEvent).where(
                    CorporateEvent.ticker == tkr,
                    CorporateEvent.event_type == ev.event_type,
                    CorporateEvent.ex_date == ev.ex_date,
                    func.round(CorporateEvent.amount, 8) == rounded_amount,
                )
            )
            if existing_near is not None:
                continue
            db.add(
                CorporateEvent(
                    ticker=tkr,
                    event_type=ev.event_type,
                    ex_date=ev.ex_date,
                    payment_date=ev.payment_date,
                    amount=rounded_amount,
                    description=ev.description,
                    data_source=ev.source,
                )
            )
            count += 1
    return count


def upsert_option_contracts(db: Session, contracts: list[OptionContractRecord]) -> int:
    if not contracts:
        return 0
    deduped: dict[str, OptionContractRecord] = {}
    for rec in contracts:
        deduped[rec.symbol.upper().strip()] = rec

    count = 0
    for sym, rec in deduped.items():
        ensure_asset(db, rec.underlying)
        existing = db.get(OptionContract, sym)
        if existing is None:
            existing = OptionContract(symbol=sym, underlying=rec.underlying)
            db.add(existing)
        existing.underlying = rec.underlying
        existing.option_type = rec.option_type
        existing.exercise_style = rec.exercise_style
        existing.strike = rec.strike
        existing.expiration_date = rec.expiration_date
        existing.contract_size = rec.contract_size
        existing.multiplier = rec.multiplier
        existing.bid = rec.bid
        existing.ask = rec.ask
        existing.last_price = rec.last_price
        existing.volume = rec.volume
        existing.trades_count = rec.trades_count
        existing.open_interest = rec.open_interest
        existing.implied_volatility = rec.implied_volatility
        existing.delta = rec.delta
        existing.gamma = rec.gamma
        existing.theta = rec.theta
        existing.vega = rec.vega
        existing.quote_date = rec.quote_date
        existing.data_quality = rec.quality.value
        existing.data_source = rec.source
        existing.updated_at = datetime.utcnow()
        count += 1
    return count


def upsert_option_history(db: Session, rows: list[OptionHistoryRecord]) -> int:
    if not rows:
        return 0
    deduped: dict[tuple[str, date], OptionHistoryRecord] = {}
    for rec in rows:
        deduped[(rec.symbol.upper().strip(), rec.trade_date)] = rec

    count = 0
    for (sym, t_date), rec in deduped.items():
        existing = db.scalar(
            select(OptionQuoteHistory).where(
                OptionQuoteHistory.symbol == sym,
                OptionQuoteHistory.trade_date == t_date,
            )
        )
        if existing is None:
            db.add(
                OptionQuoteHistory(
                    symbol=sym,
                    underlying=rec.underlying,
                    trade_date=t_date,
                    option_type=rec.option_type,
                    exercise_style=rec.exercise_style,
                    strike=rec.strike,
                    expiration_date=rec.expiration_date,
                    open=rec.open,
                    high=rec.high,
                    low=rec.low,
                    close=rec.close,
                    bid=rec.bid,
                    ask=rec.ask,
                    volume=rec.volume,
                    trades_count=rec.trades_count,
                    open_interest=rec.open_interest,
                    underlying_close=rec.underlying_close,
                    data_quality=rec.quality.value,
                    data_source=rec.source,
                )
            )
            count += 1
        else:
            existing.close = rec.close
            existing.bid = rec.bid
            existing.ask = rec.ask
            existing.volume = rec.volume
            existing.trades_count = rec.trades_count
            existing.data_quality = rec.quality.value
            existing.data_source = rec.source
    return count


def get_historical_closes(db: Session, ticker: str, up_to: date | None = None) -> list[float]:
    q = select(PriceHistory.close).where(PriceHistory.ticker == ticker.upper())
    if up_to is not None:
        q = q.where(PriceHistory.trade_date <= up_to)
    q = q.order_by(PriceHistory.trade_date.asc())
    return [float(c) for c in db.scalars(q).all() if c is not None and c > 0]


def get_price_history_bars(db: Session, ticker: str, limit: int = 800) -> list[PriceHistory]:
    q = (
        select(PriceHistory)
        .where(PriceHistory.ticker == ticker.upper())
        .order_by(PriceHistory.trade_date.desc())
        .limit(limit)
    )
    rows = list(db.scalars(q).all())
    rows.reverse()
    return rows


def sync_ticker_from_provider(
    db: Session,
    ticker: str,
    provider: MarketDataProvider | None = None,
    provider_name: str = "auto",
    range_period: str = "2y",
    sync_options: bool = True,
) -> dict:
    """Pull quote, history, dividends, and options chain with multi-provider fallback.

    Modes (`provider_name`):
    - "auto": tries brapi.dev first; falls back to Yahoo Finance (.SA) for historical
      OHLCV/dividends whenever brapi fails or returns limited history. Options are
      always fetched strictly from brapi.dev (never fabricated by Yahoo).
    - "brapi": only brapi.dev.
    - "yahoo": only Yahoo Finance (.SA) for stock history/dividends.
    """
    sym = ticker.upper().strip()
    warnings: list[str] = []
    bars_saved = 0
    events_saved = 0
    options_saved = 0
    sources_used: list[str] = []

    if provider is not None:
        fetch_res = provider.fetch_quote_and_history(
            sym, range_period=range_period, include_dividends=True
        )
        warnings.extend(fetch_res.warnings)
        if fetch_res.quote is not None:
            upsert_quote(db, fetch_res.quote)
        bars_saved = upsert_price_bars(db, fetch_res.history)
        events_saved = upsert_corporate_events(db, fetch_res.events)
        if bars_saved > 0 or fetch_res.quote is not None:
            sources_used.append(provider.name)
        if sync_options:
            opt_res = provider.fetch_options_chain(sym, side="call")
            warnings.extend(opt_res.warnings)
            options_saved = upsert_option_contracts(db, opt_res.options)
    else:
        brapi = BrapiProvider()
        yahoo = YahooFinanceProvider()
        mode = provider_name.lower().strip()

        got_quote = False
        if mode in ("auto", "brapi"):
            b_res = brapi.fetch_quote_and_history(
                sym, range_period=range_period, include_dividends=True
            )
            warnings.extend(b_res.warnings)
            if b_res.quote is not None:
                upsert_quote(db, b_res.quote)
                got_quote = True
            if b_res.history:
                bars_saved += upsert_price_bars(db, b_res.history)
            if b_res.events:
                events_saved += upsert_corporate_events(db, b_res.events)
            if got_quote or bars_saved > 0:
                sources_used.append(brapi.name)

        # Fallback (or explicit Yahoo): great for full 2y/5y B3 equity OHLCV & dividends
        need_yahoo = mode == "yahoo" or (mode == "auto" and bars_saved < 40)
        if need_yahoo:
            y_res = yahoo.fetch_quote_and_history(
                sym, range_period=range_period, include_dividends=True
            )
            warnings.extend(y_res.warnings)
            if y_res.quote is not None and not got_quote:
                upsert_quote(db, y_res.quote)
                got_quote = True
            if y_res.history:
                # Prefer Yahoo multi-year bars when brapi returned fewer bars
                if len(y_res.history) >= bars_saved:
                    bars_saved = upsert_price_bars(db, y_res.history)
                else:
                    upsert_price_bars(db, y_res.history)
            if y_res.events:
                events_saved += upsert_corporate_events(db, y_res.events)
            if y_res.history or y_res.quote is not None:
                if yahoo.name not in sources_used:
                    sources_used.append(yahoo.name)
                if mode == "auto" and brapi.name not in sources_used:
                    warnings.append(
                        f"Fallback automático: histórico de {sym} coletado via Yahoo Finance ({yf_note(sym)})."
                    )

        if sync_options and mode in ("auto", "brapi"):
            opt_res = brapi.fetch_options_chain(sym, side="call")
            warnings.extend(opt_res.warnings)
            options_saved = upsert_option_contracts(db, opt_res.options)
            if options_saved > 0 and brapi.name not in sources_used:
                sources_used.append(brapi.name)
        elif sync_options and mode == "yahoo":
            warnings.append(
                f"Yahoo Finance não fornece cadeia de opções da B3 para {sym}. "
                "Importe COTAHIST/CSV ou use brapi.dev para opções."
            )

    source_label = "+".join(sources_used) if sources_used else provider_name
    status = "SUCCESS" if (bars_saved > 0 or options_saved > 0 or sources_used) else "ERROR"
    if status == "SUCCESS" and warnings:
        status = "PARTIAL"

    try:
        db.add(
            DataSyncLog(
                source=source_label,
                target=sym,
                status=status,
                records_affected=bars_saved + events_saved + options_saved,
                message=" | ".join(warnings) if warnings else "Sincronização concluída.",
            )
        )
        db.commit()
    except Exception as exc:
        db.rollback()
        err_msg = f"Erro ao persistir dados de {sym} no SQLite: {exc}"
        logger.exception(err_msg)
        return {
            "ticker": sym,
            "provider": source_label,
            "status": "ERROR",
            "bars_saved": 0,
            "events_saved": 0,
            "options_saved": 0,
            "warnings": warnings + [err_msg],
        }

    return {
        "ticker": sym,
        "provider": source_label,
        "status": status,
        "bars_saved": bars_saved,
        "events_saved": events_saved,
        "options_saved": options_saved,
        "warnings": warnings,
    }


def yf_note(ticker: str) -> str:
    return f"{ticker.upper()}.SA — apenas ação/proventos, sem opções"


def import_cotahist_file(
    db: Session,
    content: bytes,
    filename: str,
    target_tickers: list[str] | None = None,
) -> dict:
    """Parse and persist stocks + options from an official B3 COTAHIST ZIP/TXT file."""
    parsed = parse_cotahist_bytes(content, target_tickers=target_tickers, filename=filename)
    stock_count = upsert_price_bars(db, parsed.stock_bars)
    opt_hist_count = upsert_option_history(db, parsed.option_bars)

    # Also update current option_contracts snapshot using the most recent date per option symbol
    latest_by_sym: dict[str, OptionHistoryRecord] = {}
    for rec in parsed.option_bars:
        prev = latest_by_sym.get(rec.symbol)
        if prev is None or rec.trade_date > prev.trade_date:
            latest_by_sym[rec.symbol] = rec

    snapshot_recs = [
        OptionContractRecord(
            symbol=r.symbol,
            underlying=r.underlying,
            option_type=r.option_type,
            exercise_style=r.exercise_style,
            strike=r.strike,
            expiration_date=r.expiration_date,
            bid=r.bid,
            ask=r.ask,
            last_price=r.close,
            volume=r.volume,
            trades_count=r.trades_count,
            quote_date=r.trade_date,
            quality=DataQuality.HISTORICAL,
            source=r.source,
        )
        for r in latest_by_sym.values()
        if r.expiration_date >= date.today()
    ]
    opt_snap_count = upsert_option_contracts(db, snapshot_recs)

    status = "SUCCESS" if (stock_count > 0 or opt_hist_count > 0) else "ERROR"
    if parsed.errors:
        status = "PARTIAL" if status == "SUCCESS" else "ERROR"

    db.add(
        DataSyncLog(
            source=f"cotahist:{filename}",
            target=",".join(target_tickers) if target_tickers else "ALL",
            status=status,
            records_affected=stock_count + opt_hist_count,
            message=f"{parsed.lines_scanned} linhas varridas. " + " | ".join(parsed.errors),
        )
    )
    db.commit()

    return {
        "filename": filename,
        "status": status,
        "lines_scanned": parsed.lines_scanned,
        "stock_bars_imported": stock_count,
        "option_history_imported": opt_hist_count,
        "active_option_contracts_updated": opt_snap_count,
        "errors": parsed.errors,
    }


def count_history_rows(db: Session, ticker: str) -> int:
    return int(
        db.scalar(
            select(func.count(PriceHistory.id)).where(PriceHistory.ticker == ticker.upper())
        )
        or 0
    )


def count_option_contracts(db: Session, ticker: str) -> int:
    return int(
        db.scalar(
            select(func.count(OptionContract.symbol)).where(
                OptionContract.underlying == ticker.upper()
            )
        )
        or 0
    )
