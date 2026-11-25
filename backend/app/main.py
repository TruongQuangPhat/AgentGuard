"""FastAPI application factory: CORS, error handling, routers and the Bearer scheme."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute

from app.agent.tasks import recover_interrupted_runs
from app.config import Settings, get_settings
from app.db import dispose_engine
from app.errors import CatchAllMiddleware, register_exception_handlers
from app.log_config import configure_logging
from app.routers import agent, guard, health, lab, session, shop, wallet

logger = logging.getLogger("app")

API_VERSION = "1.0.0"
DESCRIPTION = """
AgentGuard checks every payment request sent by an AI agent against the spending mandate
set by the user and returns `ALLOW`, `ASK` or `BLOCK` with an explanation in Vietnamese.

**Authentication:** call `POST /session` once, then click **Authorize** and paste the
returned `session_key`. All data is simulated: no real money, accounts or brands.
"""

CORS_ALLOWED_METHODS = ["GET", "POST", "PATCH", "OPTIONS"]
CORS_ALLOWED_HEADERS = ["Authorization", "Content-Type", "Last-Event-ID"]


def _operation_id(route: APIRoute) -> str:
    return route.name


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Runs left active by a previous process lost their task: close them as failed (D049).
    try:
        await recover_interrupted_runs()
    except Exception:
        # Startup must not crash on it; /health reports a missing database.
        logger.exception("Could not recover interrupted agent runs at startup")
    yield
    await dispose_engine()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="AgentGuard API",
        version=API_VERSION,
        description=DESCRIPTION,
        lifespan=_lifespan,
        generate_unique_id_function=_operation_id,
        separate_input_output_schemas=False,
        # No OpenTelemetry export: avoids any chance of shipping headers off the box.
        telemetry={"tracing": False, "metrics": False, "logs": False, "operation_spans": False},
    )

    register_exception_handlers(app)
    # Starlette wraps middleware in reverse order of registration: CORS ends up outermost,
    # so even 500 responses produced by CatchAllMiddleware carry CORS headers.
    app.add_middleware(CatchAllMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.frontend_origins,
        allow_origin_regex=settings.frontend_origin_regex,
        allow_methods=CORS_ALLOWED_METHODS,
        allow_headers=CORS_ALLOWED_HEADERS,
        allow_credentials=False,
        max_age=600,
    )

    for module in (health, session, guard, wallet, shop, agent, lab):
        app.include_router(module.router)
    return app


app = create_app()
