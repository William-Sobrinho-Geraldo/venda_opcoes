"""Portfolio, trade journal, and dashboard summary service."""

from __future__ import annotations

from datetime import date, timedelta
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.entities import (
    Asset,
    CorporateEvent,
    CoveredCallTrade,
    DataSyncLog,
    OptionContract,
    PortfolioPosition,
)
from app.schemas.common import DataQuality, DataSourceMeta, PreservationPreference
from app.schemas.portfolio import (
    CoveredCallTradeOut,
    DashboardAlert,
    DashboardSummaryResponse,
    PortfolioPositionOut,
    PortfolioResponse,
)


def build_portfolio_response(db: Session) -> PortfolioResponse:
    positions = list(
        db.scalars(select(PortfolioPosition).order_by(PortfolioPosition.ticker.asc())).all()
    )
    assets_map = {a.ticker: a for a in db.scalars(select(Asset)).all()}
    opt_counts_rows = db.execute(
        select(OptionContract.underlying, func.count(OptionContract.symbol))
        .where(OptionContract.expiration_date >= date.today())
        .group_by(OptionContract.underlying)
    ).all()
    opt_counts = {und: int(cnt) for und, cnt in opt_counts_rows}

    out_items: list[PortfolioPositionOut] = []
    total_cost = 0.0
    total_mv = 0.0
    has_any_price = False
    assets_with_opts = 0

    for p in positions:
        asset = assets_map.get(p.ticker)
        spot = asset.current_price if asset else None
        mv = (p.quantity * spot) if (spot is not None and p.quantity > 0) else (0.0 if p.quantity == 0 else None)
        cost = p.quantity * p.avg_price
        total_cost += cost
        if mv is not None:
            total_mv += mv
            if p.quantity > 0 and spot is not None:
                has_any_price = True

        unrealized = (mv - cost) if (mv is not None and p.quantity > 0 and p.avg_price > 0) else None
        unrealized_pct = (unrealized / cost * 100.0) if (unrealized is not None and cost > 0) else None

        cnt_opt = opt_counts.get(p.ticker, 0)
        if cnt_opt > 0:
            assets_with_opts += 1

        out_items.append(
            PortfolioPositionOut(
                id=p.id,
                ticker=p.ticker,
                asset_name=asset.name if asset else p.ticker,
                quantity=p.quantity,
                avg_price=p.avg_price,
                available_for_coverage=p.available_for_coverage,
                max_contracts=p.available_for_coverage // 100,
                current_price=spot,
                market_value=round(mv, 2) if mv is not None else None,
                cost_basis=round(cost, 2),
                unrealized_pnl=round(unrealized, 2) if unrealized is not None else None,
                unrealized_pnl_pct=round(unrealized_pct, 2) if unrealized_pct is not None else None,
                preservation_preference=PreservationPreference(p.preservation_preference),
                min_otm_probability=p.min_otm_probability,
                min_premium_yield=p.min_premium_yield,
                notes=p.notes,
                has_options=cnt_opt > 0,
                options_count=cnt_opt,
                data_quality=DataQuality(asset.data_quality) if asset else DataQuality.UNAVAILABLE,
                updated_at=p.updated_at,
            )
        )

    warnings: list[str] = []
    if not has_any_price and any(p.quantity > 0 for p in positions):
        warnings.append(
            "Alguns ativos da carteira ainda não possuem cotação carregada. Sincronize com a brapi.dev ou importe dados."
        )

    return PortfolioResponse(
        positions=out_items,
        total_cost_basis=round(total_cost, 2),
        total_market_value=round(total_mv, 2) if has_any_price else None,
        total_assets=len(out_items),
        assets_with_options=assets_with_opts,
        meta=DataSourceMeta(
            source="local_sqlite",
            quality=DataQuality.MANUAL,
            warnings=warnings,
        ),
    )


def _to_trade_out(t: CoveredCallTrade, assets_map: dict[str, Asset]) -> CoveredCallTradeOut:
    gross = t.premium_per_share * t.contracts * t.contract_size
    net = gross - t.fees
    asset = assets_map.get(t.underlying)
    spot = asset.current_price if asset else None
    dist = ((t.strike / spot) - 1.0) * 100.0 if (spot is not None and spot > 0) else None
    return CoveredCallTradeOut(
        id=t.id,
        underlying=t.underlying,
        option_symbol=t.option_symbol,
        strike=t.strike,
        expiration_date=t.expiration_date,
        open_date=t.open_date,
        contracts=t.contracts,
        contract_size=t.contract_size,
        premium_per_share=t.premium_per_share,
        fees=t.fees,
        gross_premium=round(gross, 2),
        net_premium=round(net, 2),
        status=t.status,
        close_date=t.close_date,
        buyback_price_per_share=t.buyback_price_per_share,
        exercise_style=t.exercise_style,
        is_paper=t.is_paper,
        notes=t.notes,
        current_spot=spot,
        distance_to_strike_pct=round(dist, 2) if dist is not None else None,
    )


def build_dashboard_summary(db: Session) -> DashboardSummaryResponse:
    portfolio = build_portfolio_response(db)
    assets = list(db.scalars(select(Asset)).all())
    assets_map = {a.ticker: a for a in assets}
    assets_with_live = sum(1 for a in assets if a.current_price is not None)

    today = date.today()
    month_start = date(today.year, today.month, 1)

    all_trades = list(
        db.scalars(select(CoveredCallTrade).order_by(CoveredCallTrade.expiration_date.asc())).all()
    )
    open_trades = [t for t in all_trades if t.status == "OPEN"]
    month_trades = [t for t in all_trades if t.open_date >= month_start]
    premiums_this_month = sum(
        t.premium_per_share * t.contracts * t.contract_size - t.fees for t in month_trades
    )

    yields: list[float] = []
    for t in month_trades:
        a = assets_map.get(t.underlying)
        ref_spot = a.current_price if (a and a.current_price) else t.strike
        if ref_spot and ref_spot > 0:
            yields.append((t.premium_per_share / ref_spot) * 100.0)
    avg_yield = sum(yields) / len(yields) if yields else None

    alerts: list[DashboardAlert] = []
    for t in open_trades:
        t_out = _to_trade_out(t, assets_map)
        if t_out.distance_to_strike_pct is not None:
            if t_out.distance_to_strike_pct <= 0:
                alerts.append(
                    DashboardAlert(
                        severity="DANGER",
                        category="NEAR_STRIKE",
                        ticker=t.underlying,
                        option_symbol=t.option_symbol,
                        message=(
                            f"{t.option_symbol} está ITM! Cotação atual (R$ {t_out.current_spot:.2f}) "
                            f"acima do strike (R$ {t.strike:.2f})."
                        ),
                    )
                )
            elif t_out.distance_to_strike_pct <= 3.0:
                alerts.append(
                    DashboardAlert(
                        severity="WARNING",
                        category="NEAR_STRIKE",
                        ticker=t.underlying,
                        option_symbol=t.option_symbol,
                        message=(
                            f"{t.option_symbol} está a apenas {t_out.distance_to_strike_pct:.2f}% "
                            f"do strike (R$ {t.strike:.2f})."
                        ),
                    )
                )

        days_left = (t.expiration_date - today).days
        if 0 <= days_left <= 7:
            alerts.append(
                DashboardAlert(
                    severity="INFO",
                    category="EXPIRY_SOON",
                    ticker=t.underlying,
                    option_symbol=t.option_symbol,
                    message=f"{t.option_symbol} vence em {days_left} dia(s) corrido(s).",
                )
            )

        # Check upcoming ex-dividend dates before expiry
        divs = list(
            db.scalars(
                select(CorporateEvent).where(
                    CorporateEvent.ticker == t.underlying,
                    CorporateEvent.event_type.in_(["DIVIDEND", "JCP"]),
                    CorporateEvent.ex_date >= today,
                    CorporateEvent.ex_date <= t.expiration_date,
                )
            ).all()
        )
        if divs and t.exercise_style == "AMERICAN":
            tot_div = sum(d.amount for d in divs)
            alerts.append(
                DashboardAlert(
                    severity="WARNING",
                    category="EX_DIVIDEND",
                    ticker=t.underlying,
                    option_symbol=t.option_symbol,
                    message=(
                        f"{t.option_symbol} (Americana) possui provento previsto de R$ {tot_div:.2f} "
                        f"antes do vencimento ({t.expiration_date}). Monitorar exercício antecipado."
                    ),
                )
            )

    if assets_with_live == 0:
        alerts.append(
            DashboardAlert(
                severity="INFO",
                category="DATA_MISSING",
                ticker="CARTEIRA",
                message=(
                    "Nenhum ativo possui cotações carregadas ainda. Vá em Carteira ou Analisador "
                    "para sincronizar com a brapi.dev ou importar arquivos B3 COTAHIST/CSV."
                ),
            )
        )

    upcoming_out = [
        _to_trade_out(t, assets_map)
        for t in open_trades
        if t.expiration_date <= today + timedelta(days=60)
    ][:10]

    sync_logs = list(
        db.scalars(select(DataSyncLog).order_by(DataSyncLog.created_at.desc()).limit(8)).all()
    )
    recent_syncs = [
        {
            "id": s.id,
            "source": s.source,
            "target": s.target,
            "status": s.status,
            "records_affected": s.records_affected,
            "message": s.message,
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s in sync_logs
    ]

    return DashboardSummaryResponse(
        total_monitored_equity=portfolio.total_market_value,
        total_cost_basis=portfolio.total_cost_basis,
        registered_assets=len(assets),
        assets_with_live_data=assets_with_live,
        assets_with_options=portfolio.assets_with_options,
        premiums_this_month=round(premiums_this_month, 2),
        avg_premium_yield_pct=round(avg_yield, 4) if avg_yield is not None else None,
        open_trades_count=len(open_trades),
        upcoming_expirations=upcoming_out,
        alerts=alerts,
        recent_syncs=recent_syncs,
        meta=DataSourceMeta(
            source="local_sqlite",
            quality=DataQuality.DELAYED if assets_with_live > 0 else DataQuality.UNAVAILABLE,
        ),
    )
