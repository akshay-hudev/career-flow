"""Read-through cache: Redis when REDIS_URL is set, otherwise in-process.

The in-process cache is per worker and lost on restart, which is fine for
caching provider responses for an hour. With Redis configured, every Redis
error falls back to the in-process cache for that call (and is logged), so a
Redis outage degrades hit rate but never fails a request.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from typing import Protocol

import redis.asyncio as aioredis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


class Cache(Protocol):
    backend: str

    async def get(self, key: str) -> str | None: ...

    async def set(self, key: str, value: str, ttl_seconds: int) -> None: ...

    async def ping(self) -> bool: ...

    async def close(self) -> None: ...


class TTLCache:
    """Bounded LRU cache with per-entry expiry (monotonic clock)."""

    backend = "in-process"

    def __init__(self, max_entries: int = 512) -> None:
        self._max = max_entries
        self._data: OrderedDict[str, tuple[float, str]] = OrderedDict()
        self._lock = threading.Lock()

    async def get(self, key: str) -> str | None:
        with self._lock:
            item = self._data.get(key)
            if item is None:
                return None
            expires_at, value = item
            if expires_at <= time.monotonic():
                del self._data[key]
                return None
            self._data.move_to_end(key)
            return value

    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        with self._lock:
            self._data[key] = (time.monotonic() + ttl_seconds, value)
            self._data.move_to_end(key)
            while len(self._data) > self._max:
                self._data.popitem(last=False)

    async def ping(self) -> bool:
        return True

    async def close(self) -> None:
        return None


class RedisCache:
    """Redis-backed cache that falls back to an in-process cache on errors."""

    backend = "redis"

    def __init__(self, client: aioredis.Redis, fallback: TTLCache | None = None) -> None:
        self._redis = client
        self._fallback = fallback or TTLCache()

    @classmethod
    def from_url(cls, url: str) -> RedisCache:
        client = aioredis.Redis.from_url(
            url, decode_responses=True, socket_timeout=1.0, socket_connect_timeout=1.0
        )
        return cls(client)

    @property
    def client(self) -> aioredis.Redis:
        return self._redis

    async def get(self, key: str) -> str | None:
        try:
            value = await self._redis.get(key)
            return value if isinstance(value, str) else None
        except (RedisError, OSError) as exc:
            logger.warning("cache_fallback", extra={"op": "get", "error_type": type(exc).__name__})
            return await self._fallback.get(key)

    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        try:
            await self._redis.set(key, value, ex=ttl_seconds)
        except (RedisError, OSError) as exc:
            logger.warning("cache_fallback", extra={"op": "set", "error_type": type(exc).__name__})
            await self._fallback.set(key, value, ttl_seconds)

    async def ping(self) -> bool:
        try:
            return bool(await self._redis.ping())
        except (RedisError, OSError):
            return False

    async def close(self) -> None:
        await self._redis.aclose()


def build_cache(redis_url: str | None) -> Cache:
    return RedisCache.from_url(redis_url) if redis_url else TTLCache()
