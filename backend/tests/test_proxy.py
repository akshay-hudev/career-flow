"""Client IP resolution behind proxies: X-Forwarded-For must not be client-controlled."""

from __future__ import annotations

import logging
from typing import Any

import pytest
import uvicorn
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.config import get_settings
from backend.main import create_app
from backend.proxy import DEFAULT_TRUSTED_PROXIES, ClientEntry, TrustedProxyMiddleware
from backend.tests.conftest import make_settings
from backend.tests.helpers import FakeLLM

RENDER_PEER = "10.204.7.21"  # Render's load balancer, as the app sees it
CLOUDFLARE_HOP = "172.70.1.1"  # inside 172.64.0.0/13
REAL_CLIENT = "203.0.113.9"
FORGED = "6.6.6.6"


async def resolve(
    peer: str,
    forwarded_for: str | None,
    client_entry: ClientEntry = "nearest-untrusted",
    proto: str | None = None,
) -> dict[str, Any]:
    seen: dict[str, Any] = {}

    async def app(scope: Any, receive: Any, send: Any) -> None:
        seen.update(client=scope["client"][0], scheme=scope["scheme"])

    middleware = TrustedProxyMiddleware(app, DEFAULT_TRUSTED_PROXIES, client_entry)
    headers = [(b"x-forwarded-for", forwarded_for.encode())] if forwarded_for else []
    if proto:
        headers.append((b"x-forwarded-proto", proto.encode()))
    scope = {"type": "http", "client": (peer, 40000), "headers": headers, "scheme": "http"}
    await middleware(scope, None, None)  # type: ignore[arg-type]
    return seen


@pytest.mark.parametrize(
    ("forwarded_for", "expected"),
    [
        (REAL_CLIENT, REAL_CLIENT),
        # The client sent its own header; an appending proxy added the real address.
        (f"{FORGED}, {REAL_CLIENT}", REAL_CLIENT),
        # A Cloudflare hop appended after the client is skipped.
        (f"{FORGED}, {REAL_CLIENT}, {CLOUDFLARE_HOP}", REAL_CLIENT),
        (f"{FORGED}, {REAL_CLIENT}:51000", REAL_CLIENT),  # port dropped
    ],
)
async def test_appending_proxies_use_nearest_untrusted_entry(
    forwarded_for: str, expected: str
) -> None:
    assert (await resolve(RENDER_PEER, forwarded_for))["client"] == expected


@pytest.mark.parametrize(
    "forwarded_for",
    [
        REAL_CLIENT,
        # What Render delivered on 2026-12-05 for a request carrying a forged header.
        f"{REAL_CLIENT}, {FORGED}",
        f"{REAL_CLIENT}, {FORGED}, 198.51.100.2",
    ],
)
async def test_render_uses_first_entry(forwarded_for: str) -> None:
    assert (await resolve(RENDER_PEER, forwarded_for, "first"))["client"] == REAL_CLIENT


@pytest.mark.parametrize("client_entry", ["nearest-untrusted", "first"])
async def test_untrusted_peer_cannot_set_its_address(client_entry: ClientEntry) -> None:
    seen = await resolve("198.51.100.7", FORGED, client_entry, proto="https")
    assert seen == {"client": "198.51.100.7", "scheme": "http"}


async def test_trusted_peer_without_header_and_forwarded_proto() -> None:
    seen = await resolve(RENDER_PEER, None, "first", proto="https")
    assert seen == {"client": RENDER_PEER, "scheme": "https"}


@pytest.mark.parametrize(
    ("client_entry", "chain"),
    [
        ("first", "{real}, 198.51.100.{i}"),  # Render's ordering
        ("nearest-untrusted", "198.51.100.{i}, {real}"),  # appending proxy
    ],
)
def test_forged_forwarded_for_does_not_bypass_login_rate_limit(
    migrated_db: str, client_entry: ClientEntry, chain: str
) -> None:
    settings = make_settings(RATE_LIMIT_ENABLED=True, FORWARDED_CLIENT_ENTRY=client_entry)
    app = create_app(settings, llm=FakeLLM())
    with TestClient(app, client=(RENDER_PEER, 40000)) as client:
        codes = [
            client.post(
                "/api/v1/auth/login",
                json={"email": "x@example.com", "password": "wrong-password"},
                # A fresh forged address on every attempt.
                headers={"X-Forwarded-For": chain.format(real=REAL_CLIENT, i=i)},
            ).status_code
            for i in range(11)
        ]
    assert codes[:10] == [401] * 10
    assert codes[10] == 429


@pytest.mark.parametrize("value", ["*", "10.0.0.0/8,*", "not-an-ip", "10.0.0.0/33"])
def test_trusted_proxies_rejects_wildcards_and_garbage(value: str) -> None:
    with pytest.raises(ValidationError):
        make_settings(TRUSTED_PROXIES=value)


def test_proxy_settings_parse() -> None:
    settings = make_settings(
        TRUSTED_PROXIES=" 10.0.0.0/8 , 127.0.0.1,2606:4700::/32 ", FORWARDED_CLIENT_ENTRY="first"
    )
    assert settings.TRUSTED_PROXIES == ["10.0.0.0/8", "127.0.0.1", "2606:4700::/32"]
    assert settings.FORWARDED_CLIENT_ENTRY == "first"
    assert make_settings().FORWARDED_CLIENT_ENTRY == "nearest-untrusted"
    with pytest.raises(ValidationError):
        make_settings(FORWARDED_CLIENT_ENTRY="last")


def test_plain_app_target_still_loads(monkeypatch: pytest.MonkeyPatch, migrated_db: str) -> None:
    """`uvicorn backend.main:app` (no --factory) must keep working for older start commands."""
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", migrated_db)
    monkeypatch.setenv("JOB_PROVIDER", "demo")
    get_settings.cache_clear()
    try:
        config = uvicorn.Config("backend.main:app", log_config=None)
        config.load()
        assert config.loaded
    finally:
        get_settings.cache_clear()


async def test_forwarding_headers_can_be_logged_for_diagnosis(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def app(scope: Any, receive: Any, send: Any) -> None:
        return None

    middleware = TrustedProxyMiddleware(app, DEFAULT_TRUSTED_PROXIES, log_headers=True)
    headers = [(b"x-forwarded-for", b"6.6.6.6"), (b"x-forwarded-for", REAL_CLIENT.encode())]
    scope = {"type": "http", "client": (RENDER_PEER, 1), "headers": headers, "scheme": "http"}
    with caplog.at_level(logging.INFO, logger="backend.proxy"):
        await middleware(scope, None, None)  # type: ignore[arg-type]
    record = next(r for r in caplog.records if r.getMessage() == "forwarding_headers")
    assert record.peer == RENDER_PEER  # type: ignore[attr-defined]
    assert record.headers == [  # type: ignore[attr-defined]
        "x-forwarded-for: 6.6.6.6",
        f"x-forwarded-for: {REAL_CLIENT}",
    ]
