"""Options chain and manual option quote routes."""

from __future__ import annotations

from datetime import date
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models.entities import Asset, OptionContract, OptionQuoteHistory
from app.providers.base import OptionContractRecord
from app.schemas.common import DataQuality, DataSourceMeta, ExerciseStyle, OptionType
from app.schemas.options import (
    ManualOptionQuoteInput,
    OptionContractOut,
    OptionsChainResponse,
)
from app.services.black_scholes import (
    TRADING_DAYS_YEAR,
    black_scholes_call,
    implied_volatility_call,
)
from app.services.market_data import get_historical_closes, upsert_option_contracts
from app.services.strikes_simulator import business_days_between
from app.services.volatility import annualized_volatility, compute_log_returns

router = APIRouter(prefix="/options", tags=["Options"])


@router.get(
    "/{ticker}/chain",
    response_model=OptionsChainResponse,
    summary="Cadeia de opções carregada para o ativo com gregas e filtros",
)
def get_options_chain(
    ticker: str,
    expiration_date: date | None = Query(default=None),
    option_type: str = Query(default="CALL", pattern="^(CALL|PUT|ALL)$"),
    min_otm_pct: float | None = Query(default=None),
    max_otm_pct: float | None = Query(default=None),
    min_volume: float | None = Query(default=None, ge=0),
    include_expired: bool = Query(default=False),
    risk_free_rate: float | None = Query(default=None, ge=0, le=1.0),
    db: Session = Depends(get_db),
) -> OptionsChainResponse:
    sym = ticker.upper().strip()
    asset = db.get(Asset, sym)
    spot = asset.current_price if asset else None
    r = risk_free_rate if risk_free_rate is not None else settings.default_risk_free_rate
    today = date.today()

    closes = get_historical_closes(db, sym)
    hv30 = annualized_volatility(compute_log_returns(closes), 30) if len(closes) >= 31 else None

    hist_count = int(
        db.scalar(
            select(func.count(OptionQuoteHistory.id)).where(
                OptionQuoteHistory.underlying == sym
            )
        )
        or 0
    )

    # All available expirations
    exp_q = select(OptionContract.expiration_date).where(OptionContract.underlying == sym)
    if not include_expired:
        exp_q = exp_q.where(OptionContract.expiration_date >= today)
    expirations = sorted(set(db.scalars(exp_q).all()))

    selected_exp = expiration_date
    if selected_exp is None and expirations:
        selected_exp = expirations[0]

    q = select(OptionContract).where(OptionContract.underlying == sym)
    if option_type != "ALL":
        q = q.where(OptionContract.option_type == option_type)
    if not include_expired:
        q = q.where(OptionContract.expiration_date >= today)
    if selected_exp is not None:
        q = q.where(OptionContract.expiration_date == selected_exp)
    q = q.order_by(OptionContract.strike.asc())

    contracts_orm = list(db.scalars(q).all())
    out_contracts: list[OptionContractOut] = []

    for c in contracts_orm:
        otm_pct = ((c.strike / spot) - 1.0) * 100.0 if (spot and spot > 0) else None
        if min_otm_pct is not None and otm_pct is not None and otm_pct < min_otm_pct:
            continue
        if max_otm_pct is not None and otm_pct is not None and otm_pct > max_otm_pct:
            continue
        if min_volume is not None and (c.volume is None or c.volume < min_volume):
            continue

        bdays = business_days_between(today, c.expiration_date)
        t_years = bdays / TRADING_DAYS_YEAR
        mid = (
            0.5 * (c.bid + c.ask)
            if (c.bid is not None and c.ask is not None and c.bid > 0 and c.ask > 0)
            else None
        )
        spread = (
            c.ask - c.bid
            if (c.bid is not None and c.ask is not None and c.ask >= c.bid)
            else None
        )
        spread_pct = (spread / mid * 100.0) if (spread is not None and mid and mid > 0) else None

        ref_price = c.bid if (c.bid and c.bid > 0) else (mid if mid else c.last_price)
        intrinsic = (
            max(spot - c.strike, 0.0)
            if (spot is not None and c.option_type == "CALL")
            else (max(c.strike - spot, 0.0) if spot is not None else None)
        )
        extrinsic = (
            max(ref_price - intrinsic, 0.0)
            if (ref_price is not None and intrinsic is not None)
            else None
        )

        # Solve IV & Greeks strictly without presenting HV as market IV
        iv = c.implied_volatility
        iv_source = "market_provider" if iv is not None else "unavailable"
        if iv is None and spot and ref_price and ref_price > 0 and c.option_type == "CALL":
            solved = implied_volatility_call(
                market_price=ref_price,
                spot=spot,
                strike=c.strike,
                time_years=t_years,
                risk_free_rate=r,
            )
            if solved is not None:
                iv = solved
                iv_source = "solved_black_scholes"

        delta, gamma, theta, vega = c.delta, c.gamma, c.theta, c.vega
        greeks_src = "market_provider" if delta is not None else "unavailable"
        if delta is None and spot and c.option_type == "CALL":
            sigma_for_greeks = iv if iv is not None else hv30
            if sigma_for_greeks is not None and sigma_for_greeks > 0:
                bs = black_scholes_call(
                    spot=spot,
                    strike=c.strike,
                    time_years=t_years,
                    risk_free_rate=r,
                    sigma=sigma_for_greeks,
                )
                delta = bs.delta
                gamma = bs.gamma
                theta = bs.theta_daily
                vega = bs.vega_per_1pct
                greeks_src = (
                    "bs_with_iv" if iv is not None else "bs_with_hv30_reference"
                )

        out_contracts.append(
            OptionContractOut(
                symbol=c.symbol,
                underlying=c.underlying,
                option_type=OptionType(c.option_type),
                exercise_style=ExerciseStyle(c.exercise_style),
                strike=c.strike,
                expiration_date=c.expiration_date,
                contract_size=c.contract_size,
                multiplier=c.multiplier,
                bid=c.bid,
                ask=c.ask,
                last_price=c.last_price,
                mid_price=round(mid, 4) if mid is not None else None,
                spread=round(spread, 4) if spread is not None else None,
                spread_pct=round(spread_pct, 2) if spread_pct is not None else None,
                volume=c.volume,
                trades_count=c.trades_count,
                open_interest=c.open_interest,
                implied_volatility=round(iv, 4) if iv is not None else None,
                iv_source=iv_source,
                delta=round(delta, 4) if delta is not None else None,
                gamma=round(gamma, 6) if gamma is not None else None,
                theta=round(theta, 4) if theta is not None else None,
                vega=round(vega, 4) if vega is not None else None,
                greeks_source=greeks_src,
                otm_distance_pct=round(otm_pct, 2) if otm_pct is not None else None,
                business_days_to_expiry=bdays,
                intrinsic_value=round(intrinsic, 4) if intrinsic is not None else None,
                extrinsic_value=round(extrinsic, 4) if extrinsic is not None else None,
                quote_date=c.quote_date,
                data_quality=DataQuality(c.data_quality),
                data_source=c.data_source,
                updated_at=c.updated_at,
            )
        )

    warnings: list[str] = []
    if not out_contracts:
        warnings.append(
            f"Nenhuma opção carregada para {sym}. Sincronize com a brapi.dev, importe "
            "um arquivo COTAHIST/CSV ou cadastre contratos manualmente."
        )

    quality = (
        out_contracts[0].data_quality
        if out_contracts
        else DataQuality.UNAVAILABLE
    )
    src = out_contracts[0].data_source if out_contracts else "none"

    return OptionsChainResponse(
        underlying=sym,
        spot_price=spot,
        expirations=expirations,
        selected_expiration=selected_exp,
        historical_vol_30=round(hv30, 6) if hv30 is not None else None,
        contracts=out_contracts,
        historical_records_count=hist_count,
        meta=DataSourceMeta(
            source=src,
            quality=quality,
            warnings=warnings,
        ),
    )


@router.post(
    "/manual",
    summary="Cadastrar ou atualizar manualmente uma cotação de opção",
)
def add_manual_option(payload: ManualOptionQuoteInput, db: Session = Depends(get_db)) -> dict:
    rec = OptionContractRecord(
        symbol=payload.symbol.upper().strip(),
        underlying=payload.underlying.upper().strip(),
        option_type=payload.option_type.value,
        exercise_style=payload.exercise_style.value,
        strike=payload.strike,
        expiration_date=payload.expiration_date,
        contract_size=payload.contract_size,
        multiplier=payload.multiplier,
        bid=payload.bid,
        ask=payload.ask,
        last_price=payload.last_price,
        volume=payload.volume,
        open_interest=payload.open_interest,
        implied_volatility=payload.implied_volatility,
        quote_date=payload.quote_date or date.today(),
        quality=DataQuality.MANUAL,
        source="manual_input",
    )
    upsert_option_contracts(db, [rec])
    db.commit()
    return {"status": "SUCCESS", "symbol": rec.symbol, "underlying": rec.underlying}
