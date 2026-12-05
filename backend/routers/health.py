import asyncio
import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from backend import __version__
from backend.database import Database
from backend.services.cache import Cache

router = APIRouter(tags=["Health"])
logger = logging.getLogger(__name__)


@router.get("/")
def root() -> dict[str, str]:
    return {"name": "CareerFlow API", "version": __version__, "docs": "/docs"}


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness: the process is up. Never touches dependencies."""
    return {"status": "ok"}


@router.get("/ready")
async def ready(request: Request) -> JSONResponse:
    """Readiness: the database answers. Redis is optional, so it is reported
    but does not make the service unready."""
    database: Database = request.app.state.database
    cache: Cache = request.app.state.cache
    checks: dict[str, str] = {}
    try:
        await asyncio.wait_for(run_in_threadpool(database.ping), timeout=5)
        checks["database"] = "ok"
    except Exception as exc:
        logger.warning("readiness_db_failed", extra={"error_type": type(exc).__name__})
        checks["database"] = "unavailable"
    if cache.backend == "redis":
        checks["cache"] = (
            "redis" if await cache.ping() else "redis-unavailable (in-process fallback)"
        )
    else:
        checks["cache"] = "in-process"
    ok = checks["database"] == "ok"
    return JSONResponse(
        {"status": "ready" if ok else "not_ready", "checks": checks}, status_code=200 if ok else 503
    )
