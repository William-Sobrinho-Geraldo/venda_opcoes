"""Quantitative simulation routes: probability, Monte Carlo, Covered Call, strikes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.entities import Asset, OptionContract
from app.schemas.simulation import (
    CoveredCallRequest,
    CoveredCallResponse,
    MonteCarloRequest,
    MonteCarloResponse,
    ProbabilityRequest,
    ProbabilityResponse,
    StrikesSimulationRequest,
    StrikesSimulationResponse,
)
from app.services.covered_call import calculate_covered_call
from app.services.market_data import get_historical_closes
from app.services.monte_carlo import run_monte_carlo_bootstrap, run_monte_carlo_gbm
from app.services.probability import estimate_probabilities
from app.services.strikes_simulator import simulate_strikes
from app.services.volatility import compute_log_returns

router = APIRouter(prefix="/simulation", tags=["Simulation"])


@router.post(
    "/probability",
    response_model=ProbabilityResponse,
    summary="Comparar probabilidades ITM, OTM e toque entre modelos",
)
def post_probability(req: ProbabilityRequest, db: Session = Depends(get_db)) -> ProbabilityResponse:
    closes = get_historical_closes(db, req.ticker) if req.ticker else None
    try:
        return estimate_probabilities(req, historical_closes=closes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/monte-carlo",
    response_model=MonteCarloResponse,
    summary="Executar simulação de Monte Carlo (GBM ou Bootstrap histórico)",
)
def post_monte_carlo(req: MonteCarloRequest, db: Session = Depends(get_db)) -> MonteCarloResponse:
    disc_divs = [
        (d.amount_per_share, d.days_to_ex_date)
        for d in req.discrete_dividends
        if d.amount_per_share > 0 and d.days_to_ex_date is not None and d.days_to_ex_date > 0
    ]
    try:
        if req.method == "bootstrap":
            rets = req.historical_log_returns
            if not rets and req.ticker:
                closes = get_historical_closes(db, req.ticker)
                rets = compute_log_returns(closes).tolist()
            if not rets:
                raise ValueError(
                    "Bootstrap exige historical_log_returns ou um ticker com histórico importado."
                )
            return run_monte_carlo_bootstrap(
                spot_price=req.spot_price,
                strike=req.strike,
                business_days=req.business_days,
                historical_log_returns=rets,
                risk_free_rate=req.risk_free_rate,
                discrete_dividends=disc_divs,
                num_simulations=req.num_simulations,
                seed=req.seed,
                histogram_bins=req.histogram_bins,
            )

        return run_monte_carlo_gbm(
            spot_price=req.spot_price,
            strike=req.strike,
            business_days=req.business_days,
            risk_free_rate=req.risk_free_rate,
            volatility=req.volatility,
            volatility_source=req.volatility_source,
            dividend_yield=req.dividend_yield,
            discrete_dividends=disc_divs,
            num_simulations=req.num_simulations,
            seed=req.seed,
            histogram_bins=req.histogram_bins,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/covered-call",
    response_model=CoveredCallResponse,
    summary="Calculadora completa de Covered Call (P&L, recompra e exercício antecipado)",
)
def post_covered_call(req: CoveredCallRequest) -> CoveredCallResponse:
    try:
        return calculate_covered_call(req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/strikes",
    response_model=StrikesSimulationResponse,
    summary="Simulador comparativo de múltiplos strikes OTM",
)
def post_strikes(
    req: StrikesSimulationRequest,
    db: Session = Depends(get_db),
) -> StrikesSimulationResponse:
    sym = req.ticker.upper().strip()
    asset = db.get(Asset, sym)
    spot = req.spot_price if req.spot_price is not None else (asset.current_price if asset else None)
    closes = get_historical_closes(db, sym)

    opt_q = select(OptionContract).where(
        OptionContract.underlying == sym,
        OptionContract.option_type == "CALL",
    )
    if req.expiration_date is not None:
        opt_q = opt_q.where(OptionContract.expiration_date == req.expiration_date)
    contracts = list(db.scalars(opt_q).all())

    return simulate_strikes(
        req=req,
        spot_price=spot,
        historical_closes=closes,
        real_contracts=contracts,
    )
