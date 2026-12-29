"""Opportunity ranking and dashboard summary routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.portfolio import DashboardSummaryResponse
from app.schemas.ranking import RankingResponse, RankingWeights
from app.services.dashboard import build_dashboard_summary
from app.services.ranking import compute_opportunity_ranking

opportunities_router = APIRouter(prefix="/opportunities", tags=["Opportunities"])
dashboard_router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@opportunities_router.get(
    "/ranking",
    response_model=RankingResponse,
    summary="Ranking de oportunidades com Índice de Atratividade da Covered Call",
)
def get_ranking(
    tickers: str | None = Query(default=None, description="Lista separada por vírgula, ex.: PETR4,BBSE3"),
    min_otm_probability: float = Query(default=0.85, ge=0.5, le=0.999),
    min_premium_yield_pct: float = Query(default=0.3, ge=0.0, le=50.0),
    min_otm_distance_pct: float = Query(default=1.0, ge=0.0, le=50.0),
    max_business_days: int = Query(default=60, ge=1, le=252),
    min_volume: float = Query(default=0.0, ge=0.0),
    max_spread_pct: float | None = Query(default=None, ge=0.0, le=100.0),
    only_portfolio_covered: bool = Query(default=False),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
) -> RankingResponse:
    ticker_list = [t.strip() for t in tickers.split(",") if t.strip()] if tickers else None
    return compute_opportunity_ranking(
        db=db,
        tickers=ticker_list,
        min_otm_probability=min_otm_probability,
        min_premium_yield_pct=min_premium_yield_pct,
        min_otm_distance_pct=min_otm_distance_pct,
        max_business_days=max_business_days,
        min_volume=min_volume,
        max_spread_pct=max_spread_pct,
        only_portfolio_covered=only_portfolio_covered,
        limit=limit,
    )


@opportunities_router.post(
    "/ranking",
    response_model=RankingResponse,
    summary="Ranking com pesos personalizados para o Índice de Atratividade",
)
def post_ranking_custom_weights(
    weights: RankingWeights,
    min_otm_probability: float = Query(default=0.85, ge=0.5, le=0.999),
    min_premium_yield_pct: float = Query(default=0.3, ge=0.0, le=50.0),
    min_otm_distance_pct: float = Query(default=1.0, ge=0.0, le=50.0),
    max_business_days: int = Query(default=60, ge=1, le=252),
    only_portfolio_covered: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> RankingResponse:
    return compute_opportunity_ranking(
        db=db,
        min_otm_probability=min_otm_probability,
        min_premium_yield_pct=min_premium_yield_pct,
        min_otm_distance_pct=min_otm_distance_pct,
        max_business_days=max_business_days,
        weights=weights,
        only_portfolio_covered=only_portfolio_covered,
    )


@dashboard_router.get(
    "/summary",
    response_model=DashboardSummaryResponse,
    summary="Resumo consolidado para o Dashboard",
)
def get_dashboard_summary(db: Session = Depends(get_db)) -> DashboardSummaryResponse:
    return build_dashboard_summary(db)
