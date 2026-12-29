"""Configurable Covered Call Attractiveness Index and opportunity ranking service."""

from __future__ import annotations

import math
from datetime import date, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import (
    Asset,
    CorporateEvent,
    OptionContract,
    PortfolioPosition,
)
from app.schemas.common import DataQuality, DataSourceMeta, ExerciseStyle
from app.schemas.ranking import RankedOpportunity, RankingResponse, RankingWeights
from app.services.black_scholes import (
    TRADING_DAYS_YEAR,
    black_scholes_call,
    implied_volatility_call,
)
from app.services.covered_call import evaluate_early_exercise_risk
from app.services.market_data import get_historical_closes
from app.services.strikes_simulator import business_days_between
from app.services.volatility import select_volatility_for_window


def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, v))


def compute_opportunity_ranking(
    db: Session,
    tickers: list[str] | None = None,
    min_otm_probability: float = 0.85,
    min_premium_yield_pct: float = 0.3,
    min_otm_distance_pct: float = 1.0,
    max_business_days: int = 60,
    min_volume: float = 0.0,
    max_spread_pct: float | None = None,
    risk_free_rate: float | None = None,
    weights: RankingWeights | None = None,
    only_portfolio_covered: bool = False,
    limit: int = 50,
) -> RankingResponse:
    """Evaluate and rank real option contracts using a transparent, configurable score."""
    r = risk_free_rate if risk_free_rate is not None else settings.default_risk_free_rate
    w = weights or RankingWeights()
    today = date.today()

    # Normalize weights so they sum to 1.0
    raw_w = {
        "otm_probability": w.otm_probability,
        "premium_yield": w.premium_yield,
        "otm_distance": w.otm_distance,
        "liquidity": w.liquidity,
        "spread": w.spread,
        "early_exercise_safety": w.early_exercise_safety,
        "dividend_safety": w.dividend_safety,
    }
    w_sum = sum(raw_w.values())
    norm_w = {k: (v / w_sum if w_sum > 0 else 1.0 / len(raw_w)) for k, v in raw_w.items()}

    q = select(OptionContract).where(
        OptionContract.option_type == "CALL",
        OptionContract.expiration_date >= today,
    )
    if tickers:
        q = q.where(OptionContract.underlying.in_([t.upper().strip() for t in tickers]))
    contracts = list(db.scalars(q).all())

    assets_map: dict[str, Asset] = {a.ticker: a for a in db.scalars(select(Asset)).all()}
    positions_map: dict[str, PortfolioPosition] = {
        p.ticker: p for p in db.scalars(select(PortfolioPosition)).all()
    }

    # Pre-fetch historical vols & upcoming dividends per underlying
    hv_cache: dict[str, tuple[float | None, str]] = {}
    div_cache: dict[str, list[CorporateEvent]] = {}
    for und in {c.underlying for c in contracts}:
        closes = get_historical_closes(db, und)
        hv, win = select_volatility_for_window(closes, 60)
        hv_cache[und] = (hv, f"historical_hv_{win}d" if hv is not None else "unavailable")
        upcoming = list(
            db.scalars(
                select(CorporateEvent).where(
                    CorporateEvent.ticker == und,
                    CorporateEvent.event_type.in_(["DIVIDEND", "JCP"]),
                    CorporateEvent.ex_date >= today,
                    CorporateEvent.ex_date <= today + timedelta(days=120),
                )
            ).all()
        )
        div_cache[und] = upcoming

    total_evaluated = len(contracts)
    filtered_out = 0
    ranked_items: list[RankedOpportunity] = []

    for c in contracts:
        asset = assets_map.get(c.underlying)
        if asset is None or asset.current_price is None or asset.current_price <= 0:
            filtered_out += 1
            continue

        spot = float(asset.current_price)
        pos = positions_map.get(c.underlying)
        avail_shares = pos.available_for_coverage if pos else 0
        avail_contracts = avail_shares // max(c.contract_size, 1)
        if only_portfolio_covered and avail_contracts <= 0:
            filtered_out += 1
            continue

        bdays = business_days_between(today, c.expiration_date)
        if bdays > max_business_days:
            filtered_out += 1
            continue

        otm_pct = ((c.strike / spot) - 1.0) * 100.0
        if otm_pct < min_otm_distance_pct:
            filtered_out += 1
            continue

        # Choose bid first (conservative for selling calls), else last_price
        if c.bid is not None and c.bid > 0:
            prem = float(c.bid)
            prem_source = "bid"
        elif c.last_price is not None and c.last_price > 0:
            prem = float(c.last_price)
            prem_source = "last_price"
        else:
            filtered_out += 1
            continue

        if c.volume is not None and c.volume < min_volume:
            filtered_out += 1
            continue

        spread_pct: float | None = None
        if c.bid is not None and c.ask is not None and c.ask > 0 and c.ask >= c.bid:
            mid = 0.5 * (c.bid + c.ask)
            if mid > 0:
                spread_pct = ((c.ask - c.bid) / mid) * 100.0
                if max_spread_pct is not None and spread_pct > max_spread_pct:
                    filtered_out += 1
                    continue

        t_years = bdays / TRADING_DAYS_YEAR
        hv_val, hv_src = hv_cache.get(c.underlying, (None, "unavailable"))

        iv = c.implied_volatility
        vol_source = "implied_volatility_market" if iv is not None else ""
        if iv is None:
            solved = implied_volatility_call(
                market_price=prem,
                spot=spot,
                strike=c.strike,
                time_years=t_years,
                risk_free_rate=r,
            )
            if solved is not None:
                iv = solved
                vol_source = "implied_volatility_solved"

        sigma = iv if iv is not None else hv_val
        if sigma is None or sigma <= 0:
            filtered_out += 1
            continue
        if not vol_source:
            vol_source = hv_src

        bs = black_scholes_call(
            spot=spot,
            strike=c.strike,
            time_years=t_years,
            risk_free_rate=r,
            sigma=sigma,
        )

        prob_otm = bs.prob_otm_rn
        if prob_otm < min_otm_probability:
            filtered_out += 1
            continue

        net_prem_per_share = max(prem * (1.0 - settings.default_b3_emoluments_rate), 0.0)
        yield_pct = (net_prem_per_share / spot) * 100.0
        if yield_pct < min_premium_yield_pct:
            filtered_out += 1
            continue

        ann_yield_pct = (
            math.pow(1.0 + net_prem_per_share / spot, TRADING_DAYS_YEAR / bdays) - 1.0
        ) * 100.0

        # Check upcoming dividends before expiration
        upcoming_divs = [
            ev for ev in div_cache.get(c.underlying, []) if ev.ex_date <= c.expiration_date
        ]
        exp_div_total = sum(ev.amount for ev in upcoming_divs)
        days_to_div = (
            business_days_between(today, upcoming_divs[0].ex_date) if upcoming_divs else None
        )

        style_enum = (
            ExerciseStyle(c.exercise_style)
            if c.exercise_style in ("AMERICAN", "EUROPEAN", "UNKNOWN")
            else ExerciseStyle.UNKNOWN
        )
        early_alert = evaluate_early_exercise_risk(
            spot_price=spot,
            strike=c.strike,
            premium_per_share=prem,
            exercise_style=style_enum,
            expected_dividends_per_share=exp_div_total,
            days_to_ex_dividend=days_to_div,
            business_days_to_expiry=bdays,
        )

        # Component scores (0..100)
        s_otm_prob = _clamp01((prob_otm - 0.70) / 0.28) * 100.0
        s_yield = _clamp01(ann_yield_pct / 24.0) * 100.0
        s_distance = _clamp01(otm_pct / 12.0) * 100.0

        # Liquidity score from volume & open interest (log scale)
        vol_score = _clamp01(math.log10(max((c.volume or 0.0), 1.0)) / 5.5) * 100.0
        oi_score = _clamp01(math.log10(max((c.open_interest or 0), 1)) / 4.5) * 100.0
        s_liquidity = (0.6 * vol_score + 0.4 * oi_score) if c.open_interest else vol_score

        if spread_pct is not None:
            s_spread = _clamp01(1.0 - (spread_pct / 20.0)) * 100.0
        else:
            s_spread = 50.0  # neutral when bid/ask unavailable

        risk_safety_map = {"NONE": 100.0, "LOW": 80.0, "MEDIUM": 45.0, "HIGH": 10.0}
        s_early = risk_safety_map.get(early_alert.risk_level, 60.0)
        s_div = 100.0 if exp_div_total <= 0 else (40.0 if style_enum == ExerciseStyle.AMERICAN else 85.0)

        breakdown = {
            "otm_probability": round(s_otm_prob, 1),
            "premium_yield": round(s_yield, 1),
            "otm_distance": round(s_distance, 1),
            "liquidity": round(s_liquidity, 1),
            "spread": round(s_spread, 1),
            "early_exercise_safety": round(s_early, 1),
            "dividend_safety": round(s_div, 1),
        }

        index_score = sum(norm_w[k] * breakdown[k] for k in norm_w)

        div_alert_msg = None
        if exp_div_total > 0 and days_to_div is not None:
            div_alert_msg = f"Provento R$ {exp_div_total:.2f} previsto em ~{days_to_div} pregões."

        ranked_items.append(
            RankedOpportunity(
                rank=0,
                symbol=c.symbol,
                underlying=c.underlying,
                spot_price=round(spot, 2),
                strike=round(c.strike, 2),
                expiration_date=c.expiration_date,
                business_days=bdays,
                otm_distance_pct=round(otm_pct, 2),
                premium_used=round(prem, 4),
                premium_source=prem_source,
                net_premium_per_share=round(net_prem_per_share, 4),
                premium_yield_pct=round(yield_pct, 4),
                annualized_yield_pct=round(ann_yield_pct, 2),
                prob_otm=round(prob_otm, 4),
                prob_itm=round(bs.prob_itm_rn, 4),
                prob_touch=round(bs.prob_touch_rn, 4),
                volatility_used=round(sigma, 4),
                volatility_source=vol_source,
                liquidity_score=round(s_liquidity, 1),
                spread_pct=round(spread_pct, 2) if spread_pct is not None else None,
                volume=c.volume,
                open_interest=c.open_interest,
                exercise_style=c.exercise_style,
                early_exercise_risk=early_alert.risk_level,
                dividend_alert=div_alert_msg,
                available_contracts=avail_contracts,
                estimated_total_premium=round(net_prem_per_share * avail_contracts * c.contract_size, 2),
                attractiveness_index=round(index_score, 2),
                score_breakdown=breakdown,
                data_quality=DataQuality(c.data_quality),
                data_source=c.data_source,
            )
        )

    ranked_items.sort(key=lambda x: x.attractiveness_index, reverse=True)
    top_items = ranked_items[:limit]
    for idx_rank, item in enumerate(top_items, start=1):
        item.rank = idx_rank

    warnings: list[str] = []
    if total_evaluated == 0:
        warnings.append(
            "Nenhuma opção ativa encontrada no banco local. Sincronize com a brapi.dev "
            "ou importe cadeias de opções via COTAHIST/CSV."
        )
    elif not top_items:
        warnings.append(
            f"{total_evaluated} opções avaliadas, mas nenhuma atendeu aos filtros mínimos "
            f"(P(OTM) ≥ {min_otm_probability*100:.0f}%, retorno ≥ {min_premium_yield_pct:.2f}%)."
        )

    explanation = (
        "O Índice de Atratividade da Covered Call (0 a 100) combina de forma ponderada: "
        "Probabilidade de terminar OTM, Retorno anualizado líquido do prêmio, Distância OTM, "
        "Liquidez (volume/OI), Spread bid/ask, Segurança contra exercício antecipado e "
        "Segurança em relação a datas ex-dividendo. Não prioriza apenas o maior prêmio."
    )

    return RankingResponse(
        opportunities=top_items,
        total_evaluated=total_evaluated,
        filtered_out=filtered_out,
        filters_applied={
            "min_otm_probability": min_otm_probability,
            "min_premium_yield_pct": min_premium_yield_pct,
            "min_otm_distance_pct": min_otm_distance_pct,
            "max_business_days": max_business_days,
            "min_volume": min_volume,
            "max_spread_pct": max_spread_pct,
            "only_portfolio_covered": only_portfolio_covered,
        },
        weights_used={k: round(v, 4) for k, v in norm_w.items()},
        methodology_explanation=explanation,
        meta=DataSourceMeta(
            source="ranking_engine",
            quality=DataQuality.DELAYED if top_items else DataQuality.UNAVAILABLE,
            is_simulated=False,
            warnings=warnings,
        ),
    )
