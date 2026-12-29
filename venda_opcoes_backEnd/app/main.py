"""FastAPI entrypoint for Covered Call Analyzer."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import assets, backtesting, imports, opportunities, options, portfolio, simulation
from app.core.config import settings
from app.core.database import SessionLocal, init_db
from app.core.logging_config import configure_logging
from app.services.market_data import seed_initial_assets

configure_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Inicializando banco de dados SQLite em %s", settings.resolved_database_path)
    init_db()
    with SessionLocal() as db:
        seed_initial_assets(db)
    logger.info("%s v%s pronto.", settings.app_name, settings.app_version)
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Plataforma local de análise quantitativa de estratégias de venda de opções CALL "
        "cobertas (Covered Calls) no mercado brasileiro (B3). Ferramenta exclusivamente "
        "analítica — NÃO executa ordens na corretora."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

prefix = settings.api_prefix
app.include_router(assets.router, prefix=prefix)
app.include_router(options.router, prefix=prefix)
app.include_router(simulation.router, prefix=prefix)
app.include_router(backtesting.router, prefix=prefix)
app.include_router(portfolio.router, prefix=prefix)
app.include_router(opportunities.opportunities_router, prefix=prefix)
app.include_router(opportunities.dashboard_router, prefix=prefix)
app.include_router(imports.router, prefix=prefix)


@app.get("/", tags=["Health"])
def health_check() -> dict:
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "status": "ok",
        "docs": "/docs",
        "brapi_token_configured": bool(settings.brapi_token),
    }
