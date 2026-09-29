import asyncio
import contextlib
import logging
import os
import sys
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.admin import router as admin_router
from src.api.auth import router as auth_router
from src.api.bank_accounts import router as bank_accounts_router
from src.api.bankhub import router as bankhub_router
from src.api.budgets import router as budgets_router
from src.api.categories import router as categories_router
from src.api.csv_import import router as csv_import_router
from src.api.goals import router as goals_router
from src.api.memory import router as memory_router
from src.api.notifications import router as notifications_router
from src.api.ocr import router as ocr_router
from src.api.proposals import router as proposals_router
from src.api.recurring import router as recurring_router
from src.api.routes import router
from src.api.sepay import router as sepay_router
from src.api.transactions import router as transactions_router
from src.api.tts import router as tts_router
from src.api.usage import router as usage_router
from src.api.wallet import router as wallet_router
from src.config import get_settings, validate_production_settings
from src.db.base import get_db
from src.services.alerts import alert_scheduler_loop
from src.services.health import check_database, check_llm_status
from src.services.rate_limit import rate_limit_rule, request_rate_limiter
from src.services.request_context import RequestIdLogFilter, new_request_id, request_id_var
from src.services.scheduler import spending_pattern_scheduler_loop

settings = get_settings()

# LangChain's tracing bootstrap reads these directly from os.environ, not through
# Settings — loading .env via pydantic-settings doesn't populate the real process
# environment the way Railway's injected env vars already do, so this is required
# for local dev to trace (a no-op in production, where the vars are already real
# env vars pydantic-settings just also happened to read). Guarded against pytest:
# this module is imported by the test suite too (conftest.py fixtures), and without
# this guard every test run would silently send real traces (tool-call unit tests
# invoke @tool-decorated functions directly, which LangChain traces the same as a
# real chat turn) to whatever real project the developer's own .env points at.
if settings.langchain_tracing_v2 and settings.langchain_api_key and "pytest" not in sys.modules:
    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    os.environ["LANGCHAIN_API_KEY"] = settings.langchain_api_key
    os.environ["LANGCHAIN_PROJECT"] = settings.langchain_project

logging.basicConfig(
    level=getattr(logging, settings.log_level),
    format="%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s",
)
for _handler in logging.root.handlers:
    _handler.addFilter(RequestIdLogFilter())
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    validate_production_settings(settings)
    logger.info("Starting %s in %s mode", settings.app_name, settings.app_env)
    scheduler_task = asyncio.create_task(
        spending_pattern_scheduler_loop(settings.spending_pattern_check_interval_minutes * 60)
    )
    alert_task = asyncio.create_task(alert_scheduler_loop(settings.alert_check_interval_minutes * 60))
    yield
    for task in (scheduler_task, alert_task):
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    logger.info("Shutting down...")


app = FastAPI(
    title="AI20K Agent",
    description="AI Agent built with LangGraph",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins.split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def enforce_rate_limits(request: Request, call_next):
    if settings.app_env == "production":
        rule = rate_limit_rule(request, settings)
        if rule is not None:
            key, limit = rule
            retry_after = await request_rate_limiter.check(key, limit)
            if retry_after is not None:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Quá nhiều yêu cầu. Vui lòng thử lại sau."},
                    headers={"Retry-After": str(retry_after)},
                )
    return await call_next(request)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Baseline hardening headers absent from FastAPI's defaults. Strict-Transport-
    Security is safe to send unconditionally — browsers only honor it on a response
    actually delivered over HTTPS, so it's a no-op over local plain-HTTP dev. A real
    Content-Security-Policy is deliberately NOT included here: it needs every script/
    style/font/API origin the frontend actually uses enumerated first, or it silently
    breaks the app — a separate, frontend-asset-audit task, not a drop-in header."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    return response


@app.middleware("http")
async def add_correlation_id(request: Request, call_next):
    """Stamps every request with a correlation id — reused from an incoming
    X-Request-ID header if the caller already has one (e.g. chained from the
    frontend), otherwise generated fresh. Available to logging (via a ContextVar
    filter) and to AgentLog rows for the rest of the request's lifetime."""
    request_id = request.headers.get("X-Request-ID") or new_request_id()
    token = request_id_var.set(request_id)
    try:
        response = await call_next(request)
    finally:
        request_id_var.reset(token)
    response.headers["X-Request-ID"] = request_id
    return response

app.include_router(auth_router, prefix="/api/v1", tags=["auth"])
app.include_router(router, prefix="/api/v1")
app.include_router(categories_router, prefix="/api/v1", tags=["categories"])
app.include_router(transactions_router, prefix="/api/v1", tags=["transactions"])
app.include_router(csv_import_router, prefix="/api/v1", tags=["csv-import"])
app.include_router(ocr_router, prefix="/api/v1", tags=["ocr"])
app.include_router(budgets_router, prefix="/api/v1", tags=["budgets"])
app.include_router(goals_router, prefix="/api/v1", tags=["goals"])
app.include_router(memory_router, prefix="/api/v1", tags=["memory"])
app.include_router(notifications_router, prefix="/api/v1", tags=["notifications"])
app.include_router(proposals_router, prefix="/api/v1", tags=["proposals"])
app.include_router(recurring_router, prefix="/api/v1", tags=["recurring"])
app.include_router(usage_router, prefix="/api/v1", tags=["usage"])
app.include_router(wallet_router, prefix="/api/v1", tags=["wallet"])
app.include_router(admin_router, prefix="/api/v1", tags=["admin"])
app.include_router(bank_accounts_router, prefix="/api/v1", tags=["bank-accounts"])
app.include_router(sepay_router, prefix="/api/v1", tags=["sepay"])
app.include_router(bankhub_router, prefix="/api/v1", tags=["bankhub"])
app.include_router(tts_router, prefix="/api/v1", tags=["tts"])


@app.get("/health")
async def health(db: AsyncSession = Depends(get_db)):
    """Liveness + live dependency checks — status stays 'ok' as long as the process
    itself can respond; database_status/ai_model_status report the real state of each
    dependency instead of assuming they're fine."""
    database_status = "online" if await check_database(db) else "offline"
    return {
        "status": "ok",
        "env": settings.app_env,
        "database_status": database_status,
        "ai_model_status": await check_llm_status(),
    }
