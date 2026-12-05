"""Fixed-window rate limiting for abuse-prone endpoints.

Auth endpoints are limited per client IP (credential stuffing, sign-up spam);
LLM, upload and search endpoints per user (they spend paid or quota-limited
upstream calls). Counters live in Redis when REDIS_URL is set, so limits hold
across instances; otherwise in process memory (per worker). A fixed window
can admit up to 2x the limit across a window boundary, which is acceptable
for abuse protection and much simpler than a sliding log.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import redis.asyncio as aioredis
from fastapi import Depends, Request
from redis.exceptions import RedisError

from backend.dependencies import get_current_user
from backend.errors import RateLimitedError
from backend.models.models import User

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Limit:
    scope: str
    max_requests: int
    window_seconds: int


# Central list so limits are easy to review and to document.
LOGIN = Limit("login", 10, 60)
REGISTER = Limit("register", 5, 60 * 10)
UPLOAD = Limit("upload", 10, 60 * 10)
JOB_SEARCH = Limit("job_search", 30, 60)
LLM = Limit("llm", 20, 60 * 10)


class MemoryWindowStore:
    def __init__(self, max_keys: int = 50_000) -> None:
        self._counts: dict[str, tuple[int, float]] = {}
        self._lock = threading.Lock()
        self._max_keys = max_keys

    async def hit(self, key: str, window_seconds: int) -> tuple[int, int]:
        """Increment and return (count in current window, seconds until reset)."""
        now = time.monotonic()
        with self._lock:
            count, expires_at = self._counts.get(key, (0, 0.0))
            if expires_at <= now:
                count, expires_at = 0, now + window_seconds
            count += 1
            self._counts[key] = (count, expires_at)
            if len(self._counts) > self._max_keys:
                self._counts = {k: v for k, v in self._counts.items() if v[1] > now}
        return count, max(1, math.ceil(expires_at - now))


class RedisWindowStore:
    def __init__(self, client: aioredis.Redis, fallback: MemoryWindowStore) -> None:
        self._redis = client
        self._fallback = fallback

    async def hit(self, key: str, window_seconds: int) -> tuple[int, int]:
        try:
            async with self._redis.pipeline(transaction=True) as pipe:
                pipe.set(key, 0, ex=window_seconds, nx=True)
                pipe.incr(key)
                pipe.ttl(key)
                _, count, ttl = await pipe.execute()
            return int(count), max(1, int(ttl))
        except (RedisError, OSError) as exc:
            logger.warning("rate_limit_fallback", extra={"error_type": type(exc).__name__})
            return await self._fallback.hit(key, window_seconds)


class RateLimiter:
    def __init__(self, store: MemoryWindowStore | RedisWindowStore, enabled: bool = True) -> None:
        self._store = store
        self.enabled = enabled

    async def check(self, limit: Limit, identity: str) -> None:
        if not self.enabled:
            return
        count, reset_in = await self._store.hit(
            f"rl:{limit.scope}:{identity}", limit.window_seconds
        )
        if count > limit.max_requests:
            logger.info("rate_limited", extra={"scope": limit.scope})
            raise RateLimitedError(retry_after=reset_in)


def _limiter(request: Request) -> RateLimiter:
    limiter: RateLimiter = request.app.state.rate_limiter
    return limiter


def client_ip(request: Request) -> str:
    # TrustedProxyMiddleware has already replaced the proxy's address with the
    # right-most untrusted X-Forwarded-For entry (see backend/proxy.py).
    return request.client.host if request.client else "unknown"


def limit_by_ip(limit: Limit) -> Callable[[Request], Awaitable[None]]:
    async def dependency(request: Request) -> None:
        await _limiter(request).check(limit, client_ip(request))

    return dependency


def limit_by_user(limit: Limit) -> Callable[..., Awaitable[None]]:
    async def dependency(request: Request, user: User = Depends(get_current_user)) -> None:
        await _limiter(request).check(limit, f"user:{user.id}")

    return dependency
