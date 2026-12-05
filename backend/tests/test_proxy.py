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
from backend.proxy import DEFAULT_TRUSTED_PROXIES, TrustedProxyMiddleware
from backend.tests.conftest import make_settings
from backend.tests.helpers import FakeLLM

RENDER_PEER = "10.204.7.21"  # Render's load balancer, as the app sees it
CLOUDFLARE_HOP = "172.70.1.1"  # inside 172.64.0.0/13
REAL_CLIENT = "203.0.113.9"


async def resolved_client(peer: str, forwarded_for: str | None) -> str:
    seen: dict[str, Any] = {}

    async def app(scope: Any, receive: Any, send: Any) -> None:
        seen["client"] = scope["client"][0]

    middleware = TrustedProxyMiddleware(app, DEFAULT_TRUSTED_PROXIES)
    headers = [(b"x-forwarded-for", forwarded_for.encode())] if forwarded_for else []
    scope = {"type": "http", "client": (peer, 40000), "headers": headers, "scheme": "http"}
    await middleware(scope, None, None)  # type: ignore[arg-type]
    return str(seen["client"])


@pytest.mark.parametrize(
    ("peer", "forwarded_for", "expected"),
    [
        (RENDER_PEER, REAL_CLIENT, REAL_CLIENT),
        # The client sent its own X-Forwarded-For; the proxy appended the real address.
        (RENDER_PEER, f"6.6.6.6, {REAL_CLIENT}", REAL_CLIENT),
        # Cloudflare's egress address is appended after the client and skipped.
        (RENDER_PEER, f"6.6.6.6, {REAL_CLIENT}, {CLOUDFLARE_HOP}", REAL_CLIENT),
        # A direct, untrusted peer cannot set its address with the header at all.
        ("198.51.100.7", "6.6.6.6", "198.51.100.7"),
        (RENDER_PEER, None, RENDER_PEER),
    ],
)
async def test_client_ip_is_rightmost_untrusted_address(
    peer: str, forwarded_for: str | None, expected: str
) -> None:
    assert await resolved_client(peer, forwarded_for) == expected


def test_forged_forwarded_for_does_not_bypass_login_rate_limit(migrated_db: str) -> None:
    app = create_app(make_settings(RATE_LIMIT_ENABLED=True), llm=FakeLLM())
    with TestClient(app, client=(RENDER_PEER, 40000)) as client:
        codes = [
            client.post(
                "/api/v1/auth/login",
                json={"email": "x@example.com", "password": "wrong-password"},
                # A fresh forged address on every attempt.
                headers={"X-Forwarded-For": f"198.51.100.{i}, {REAL_CLIENT}"},
            ).status_code
            for i in range(11)
        ]
    assert codes[:10] == [401] * 10
    assert codes[10] == 429


async def test_untrusted_peer_sending_forwarded_for_is_logged_once(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def app(scope: Any, receive: Any, send: Any) -> None:
        return None

    middleware = TrustedProxyMiddleware(app, ["10.0.0.0/8"])
    scope = {
        "type": "http",
        "client": ("198.51.100.7", 1),
        "headers": [(b"x-forwarded-for", b"6.6.6.6")],
        "scheme": "http",
    }
    with caplog.at_level(logging.WARNING, logger="backend.proxy"):
        for _ in range(3):
            await middleware(scope, None, None)  # type: ignore[arg-type]
    warnings = [r for r in caplog.records if r.getMessage() == "proxy_peer_not_trusted"]
    assert len(warnings) == 1
    assert warnings[0].peer == "198.51.100.7"  # type: ignore[attr-defined]


@pytest.mark.parametrize("value", ["*", "10.0.0.0/8,*", "not-an-ip", "10.0.0.0/33"])
def test_trusted_proxies_rejects_wildcards_and_garbage(value: str) -> None:
    with pytest.raises(ValidationError):
        make_settings(TRUSTED_PROXIES=value)


def test_trusted_proxies_accepts_a_comma_separated_list() -> None:
    settings = make_settings(TRUSTED_PROXIES=" 10.0.0.0/8 , 127.0.0.1,2606:4700::/32 ")
    assert settings.TRUSTED_PROXIES == ["10.0.0.0/8", "127.0.0.1", "2606:4700::/32"]
    assert "10.0.0.0/8" in make_settings().TRUSTED_PROXIES  # default includes Render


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
