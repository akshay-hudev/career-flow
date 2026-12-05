"""Application factory.

Run with ``uvicorn backend.main:create_app --factory``. Building the app in a
function (instead of at import time) means configuration is validated exactly
once at startup and tests can build an app from explicit settings.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend import __version__
from backend.config import Settings, get_settings
from backend.database import Database
from backend.errors import register_error_handlers
from backend.observability import (
    BodySizeLimitMiddleware,
    RequestContextMiddleware,
    configure_logging,
)
from backend.proxy import TrustedProxyMiddleware, warn_if_server_trusts_every_proxy
from backend.rate_limit import MemoryWindowStore, RateLimiter, RedisWindowStore
from backend.routers import auth, health, interview, jobs, match, resume
from backend.services.cache import RedisCache, build_cache
from backend.services.job_search import AdzunaProvider, DemoProvider, JobProvider, JobSearchService
from backend.services.llm import GeminiClient, LLMClient, UnconfiguredLLMClient

logger = logging.getLogger("careerflow")

# Multipart framing overhead on top of the file itself.
_MULTIPART_OVERHEAD = 64 * 1024


def _build_llm(settings: Settings) -> LLMClient:
    if settings.GEMINI_API_KEY is None:
        logger.warning("llm_not_configured: guidance endpoints will run in degraded mode")
        return UnconfiguredLLMClient()
    return GeminiClient(
        settings.GEMINI_API_KEY.get_secret_value(),
        settings.GEMINI_MODEL,
        timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
        max_attempts=settings.LLM_MAX_ATTEMPTS,
    )


def _build_provider(settings: Settings, http: httpx.AsyncClient) -> JobProvider:
    if settings.JOB_PROVIDER == "demo":
        logger.warning("job_provider_demo: serving labelled sample listings, not real jobs")
        return DemoProvider()
    if not (settings.ADZUNA_APP_ID and settings.ADZUNA_APP_KEY):
        # Only reachable outside production (production config refuses this).
        raise RuntimeError("JOB_PROVIDER=adzuna needs ADZUNA_APP_ID and ADZUNA_APP_KEY.")
    return AdzunaProvider(
        http,
        settings.ADZUNA_APP_ID,
        settings.ADZUNA_APP_KEY.get_secret_value(),
        settings.ADZUNA_COUNTRY,
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    http = httpx.AsyncClient(
        timeout=httpx.Timeout(settings.JOB_SEARCH_TIMEOUT_SECONDS, connect=5.0),
        headers={"User-Agent": f"careerflow/{__version__}"},
    )
    cache = build_cache(settings.REDIS_URL)
    memory_store = MemoryWindowStore()
    store = (
        RedisWindowStore(cache.client, memory_store)
        if isinstance(cache, RedisCache)
        else memory_store
    )
    warn_if_server_trusts_every_proxy()
    app.state.cache = cache
    app.state.rate_limiter = RateLimiter(store, enabled=settings.RATE_LIMIT_ENABLED)
    app.state.llm = getattr(app.state, "llm", None) or _build_llm(settings)
    app.state.job_search = JobSearchService(
        _build_provider(settings, http), cache, settings.CACHE_TTL_SECONDS
    )
    logger.info(
        "startup",
        extra={
            "env": settings.APP_ENV,
            "version": __version__,
            "cache": cache.backend,
            "job_provider": settings.JOB_PROVIDER,
            "llm": type(app.state.llm).__name__,
        },
    )
    try:
        yield
    finally:
        await http.aclose()
        await cache.close()
        app.state.database.dispose()
        logger.info("shutdown")


def create_app(settings: Settings | None = None, *, llm: LLMClient | None = None) -> FastAPI:
    settings = settings or get_settings()  # raises on invalid configuration
    configure_logging(settings.LOG_LEVEL, settings.LOG_JSON)

    app = FastAPI(
        title="CareerFlow API",
        description="Resume parsing, job search with resume-based ranking, and AI career guidance.",
        version=__version__,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.database = Database(
        settings.DATABASE_URL,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
    )
    app.state.llm = llm  # tests inject a fake; otherwise built at startup

    register_error_handlers(app)

    # Starlette wraps middleware in reverse order of addition. The proxy layer
    # is outermost so the access log and rate limits see the resolved client
    # IP; CORS sits just inside it so even 413/500 responses carry CORS headers.
    app.add_middleware(
        BodySizeLimitMiddleware, max_bytes=settings.MAX_UPLOAD_BYTES + _MULTIPART_OVERHEAD
    )
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=False,  # bearer tokens, no cookies
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
        max_age=600,
    )
    app.add_middleware(
        TrustedProxyMiddleware,
        trusted=settings.TRUSTED_PROXIES,
        log_headers=settings.LOG_FORWARDING_HEADERS,
    )

    for router in (
        health.router,
        auth.router,
        resume.router,
        jobs.router,
        match.router,
        interview.router,
    ):
        app.include_router(router)
    return app


# Start commands written as `uvicorn backend.main:app` (without --factory)
# keep working: uvicorn sees that `app` is a callable factory and calls it.
app = create_app
