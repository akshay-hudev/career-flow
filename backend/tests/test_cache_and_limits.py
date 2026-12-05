"""Cache, cache keys and rate-limit stores. Redis tests use a real server when
TEST_REDIS_URL is set (CI runs one) and are skipped otherwise."""

import os
import uuid

import pytest

from backend.errors import RateLimitedError
from backend.rate_limit import Limit, MemoryWindowStore, RateLimiter, RedisWindowStore
from backend.schemas.jobs import JobPosting
from backend.services import cache as cache_module
from backend.services.cache import RedisCache, TTLCache, build_cache
from backend.services.job_search import DemoProvider, JobQuery, JobSearchService

REDIS_URL = os.environ.get("TEST_REDIS_URL")
needs_redis = pytest.mark.skipif(not REDIS_URL, reason="TEST_REDIS_URL not set")


async def test_ttl_cache_expires_entries(monkeypatch: pytest.MonkeyPatch) -> None:
    now = [1000.0]
    monkeypatch.setattr(cache_module.time, "monotonic", lambda: now[0])
    cache = TTLCache()
    await cache.set("k", "v", ttl_seconds=10)
    assert await cache.get("k") == "v"
    now[0] += 10.1
    assert await cache.get("k") is None


async def test_ttl_cache_evicts_least_recently_used() -> None:
    cache = TTLCache(max_entries=2)
    await cache.set("a", "1", 60)
    await cache.set("b", "2", 60)
    await cache.get("a")  # touch a, so b is the LRU entry
    await cache.set("c", "3", 60)
    assert (await cache.get("a"), await cache.get("b"), await cache.get("c")) == ("1", None, "3")


def test_cache_key_covers_every_parameter_and_normalises() -> None:
    base = JobQuery("Python Developer", "India", 20)
    assert base.cache_key("adzuna") == JobQuery("  python   developer ", "INDIA", 20).cache_key(
        "adzuna"
    )
    variants = [
        JobQuery("Python Developer", "India", 10),
        JobQuery("Python Developer", "Pune", 20),
        JobQuery("Python Developer", "India", 20, page=2),
        JobQuery("Java Developer", "India", 20),
    ]
    keys = {base.cache_key("adzuna"), base.cache_key("demo")} | {
        v.cache_key("adzuna") for v in variants
    }
    assert len(keys) == 6


async def test_service_serves_second_identical_query_from_cache() -> None:
    calls: list[JobQuery] = []

    class CountingProvider(DemoProvider):
        async def search(self, query: JobQuery) -> list[JobPosting]:
            calls.append(query)
            return await super().search(query)

    service = JobSearchService(CountingProvider(), TTLCache(), ttl_seconds=60)
    first = await service.search(JobQuery("python", "India", 5))
    second = await service.search(JobQuery("python", "India", 5))
    assert (first.cached, second.cached, len(calls)) == (False, True, 1)
    assert first.jobs == second.jobs


async def test_unreachable_redis_falls_back_to_memory() -> None:
    cache = RedisCache.from_url("redis://127.0.0.1:1/0")
    await cache.set("k", "v", 60)
    assert await cache.get("k") == "v"
    assert await cache.ping() is False
    await cache.close()


def test_build_cache_picks_backend() -> None:
    assert build_cache(None).backend == "in-process"
    assert build_cache("redis://localhost:6379/0").backend == "redis"


@needs_redis
async def test_redis_cache_round_trip() -> None:
    assert REDIS_URL
    cache = RedisCache.from_url(REDIS_URL)
    key = f"test:{uuid.uuid4()}"
    assert await cache.ping() is True
    await cache.set(key, "value", 30)
    assert await cache.get(key) == "value"
    assert 0 < await cache.client.ttl(key) <= 30
    await cache.close()


async def test_memory_window_counts_and_resets(monkeypatch: pytest.MonkeyPatch) -> None:
    import backend.rate_limit as rl

    now = [500.0]
    monkeypatch.setattr(rl.time, "monotonic", lambda: now[0])
    limiter = RateLimiter(MemoryWindowStore())
    limit = Limit("t", 2, 60)
    await limiter.check(limit, "ip")
    await limiter.check(limit, "ip")
    with pytest.raises(RateLimitedError) as exc:
        await limiter.check(limit, "ip")
    assert exc.value.headers == {"Retry-After": "60"}
    await limiter.check(limit, "other-ip")  # separate bucket
    now[0] += 61
    await limiter.check(limit, "ip")  # new window


async def test_disabled_limiter_never_blocks() -> None:
    limiter = RateLimiter(MemoryWindowStore(), enabled=False)
    for _ in range(5):
        await limiter.check(Limit("t", 1, 60), "ip")


@needs_redis
async def test_redis_window_is_shared_across_limiters() -> None:
    assert REDIS_URL
    cache = RedisCache.from_url(REDIS_URL)
    a = RateLimiter(RedisWindowStore(cache.client, MemoryWindowStore()))
    b = RateLimiter(RedisWindowStore(cache.client, MemoryWindowStore()))
    limit = Limit(f"shared-{uuid.uuid4()}", 2, 30)
    await a.check(limit, "ip")
    await b.check(limit, "ip")
    with pytest.raises(RateLimitedError):
        await a.check(limit, "ip")  # two "instances" share one counter
    await cache.close()
