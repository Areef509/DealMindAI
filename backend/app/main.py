
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI

from backend.app.api.accounts import router as accounts_router
from backend.app.api.auth import router as auth_router
from backend.app.api.contacts import router as contacts_router
from backend.app.api.cross_deal_learning import (
    router as cross_deal_learning_router,
)
from backend.app.api.deal_outcomes import router as deal_outcomes_router
from backend.app.api.evidence import router as evidence_router
from backend.app.api.health import router as health_router
from backend.app.api.historical_outcome_import import (
    router as historical_outcome_import_router,
)
from backend.app.api.interactions import router as interactions_router
from backend.app.api.memory_recall import router as memory_recall_router
from backend.app.api.memory_reflect import router as memory_reflect_router
from backend.app.api.memory_sync import router as memory_sync_router
from backend.app.api.opportunities import router as opportunities_router
from backend.app.core.config import get_settings
from backend.app.core.logging import configure_logging

settings = get_settings()
configure_logging()

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        "application_starting",
        environment=settings.app_env,
    )

    yield

    logger.info("application_stopping")


app = FastAPI(
    title=settings.app_name,
    description=(
        "Enterprise Revenue Intelligence and "
        "Deal Execution Platform."
    ),
    version="0.1.0",
    debug=settings.debug,
    lifespan=lifespan,
)

app.include_router(
    health_router,
    prefix=settings.api_v1_prefix,
)

app.include_router(
    auth_router,
    prefix=settings.api_v1_prefix,

)

app.include_router(
    accounts_router,
    prefix=settings.api_v1_prefix,
)

app.include_router(
    opportunities_router,
    prefix=settings.api_v1_prefix,
)

app.include_router(
    interactions_router,
    prefix=settings.api_v1_prefix,
)

app.include_router(
    evidence_router,
    prefix=settings.api_v1_prefix,
)

app.include_router(
    memory_sync_router,
    prefix=settings.api_v1_prefix,
)
app.include_router(
    memory_reflect_router,
    prefix=settings.api_v1_prefix,
)

app.include_router(
    deal_outcomes_router,
    prefix=settings.api_v1_prefix,
)

app.include_router(
    cross_deal_learning_router,
    prefix=settings.api_v1_prefix,
)

app.include_router(
    historical_outcome_import_router,
    prefix=settings.api_v1_prefix,
)
app.include_router(memory_recall_router, prefix=settings.api_v1_prefix)

app.include_router(contacts_router, prefix=settings.api_v1_prefix)





@app.get("/", tags=["System"])
async def root() -> dict:
    return {
        "name": settings.app_name,
        "version": "0.1.0",
        "message": "DealMind AI backend is running.",
        "documentation": "/docs",
    }

from backend.app.api.outcome_memory_sync import router as outcome_memory_sync_router

app.include_router(
    outcome_memory_sync_router,
    prefix=settings.api_v1_prefix,
)
