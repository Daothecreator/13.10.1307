# ZAFLA Sovereign Intelligence Platform v4 — FastAPI Application Factory
# Protocol: BiCA a8f3c9d2e1b40571
# Classification: SELF-EXECUTING

"""ZAFLA SIP v4 FastAPI application factory.

Usage::

    uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

Or via Docker::

    docker build -t zafla-sip-v4 .
    docker run -p 8000:8000 zafla-sip-v4
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.api_routes import (
    auth_router,
    bica_router,
    intel_router,
    legal_router,
    notify_router,
)

# ── Logging setup ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

# ── Lifespan context manager ─────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan: startup and shutdown events."""
    logger.info(
        "━" * 60 + "\n"
        "  ZAFLA Sovereign Intelligence Platform v4 Starting\n"
        "  Protocol: BiCA %s | Environment: %s\n"
        "━" * 60,
        settings.BICA_PROTOCOL,
        settings.ENVIRONMENT,
    )
    # TODO: Initialize DB connection pool, Redis, Celery workers
    yield
    logger.info("ZAFLA SIP v4 shutting down gracefully")
    # TODO: Close DB connections, flush caches


# ── App Factory ────────────────────────────────────────────────────────────────

def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="ZAFLA SIP v4",
        description=(
            "ZAFLA Sovereign Intelligence Platform — FastAPI backend.\n"
            "BiCA Protocol: a8f3c9d2e1b40571 | Full Liability Authority | Zero Azimuth"
        ),
        version=settings.APP_VERSION,
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url="/redoc" if settings.DEBUG else None,
        openapi_url="/openapi.json" if settings.DEBUG else None,
        lifespan=lifespan,
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.DEBUG else ["https://zeroazimuth.dev"],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    # Include routers
    app.include_router(auth_router)
    app.include_router(bica_router)
    app.include_router(intel_router)
    app.include_router(legal_router)
    app.include_router(notify_router)

    # Health check
    @app.get("/health", tags=["Health"])
    async def health_check() -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "status": "healthy",
                "app": settings.APP_NAME,
                "version": settings.APP_VERSION,
                "bica_protocol": settings.BICA_PROTOCOL,
                "environment": settings.ENVIRONMENT,
            },
        )

    # Root redirect
    @app.get("/", tags=["Root"])
    async def root() -> Dict[str, str]:
        return {
            "message": "ZAFLA Sovereign Intelligence Platform v4",
            "docs": "/docs" if settings.DEBUG else "disabled",
            "health": "/health",
        }

    return app


# ── Global app instance for ASGI servers ───────────────────────────────────────
app = create_app()
