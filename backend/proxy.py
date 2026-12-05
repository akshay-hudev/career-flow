"""Client IP resolution behind trusted reverse proxies.

In production a request passes through Cloudflare and Render's load balancer
before it reaches the app. Each proxy appends the address it received the
request from to X-Forwarded-For; everything to the left of those entries was
sent by the client and can be forged. So X-Forwarded-For is read only when the
direct peer is a trusted proxy, and the client IP is the right-most entry that
is not itself a trusted proxy. uvicorn's ``ProxyHeadersMiddleware`` implements
that walk. This module supplies the trusted list and installs the middleware
inside the app rather than on the server command line, so every start command
gets the same behaviour and the rule is covered by tests.

Trusting ``*`` would make uvicorn take the LEFT-most entry, which the client
controls, and per-IP rate limits could be bypassed by sending a new
X-Forwarded-For value with every request. Settings reject it.
"""

from __future__ import annotations

import ipaddress
import logging
from collections.abc import Iterable, Sequence

from starlette.types import ASGIApp, Receive, Scope, Send
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

logger = logging.getLogger(__name__)

LOOPBACK = ("127.0.0.1", "::1")

# Render forwards traffic to the service from its private network.
RENDER_PRIVATE_NETWORK = ("10.0.0.0/8",)

# Published at https://www.cloudflare.com/ips/ (checked 2026-12-05).
CLOUDFLARE = (
    "173.245.48.0/20",
    "103.21.244.0/22",
    "103.22.200.0/22",
    "103.31.4.0/22",
    "141.101.64.0/18",
    "108.162.192.0/18",
    "190.93.240.0/20",
    "188.114.96.0/20",
    "197.234.240.0/22",
    "198.41.128.0/17",
    "162.158.0.0/15",
    "104.16.0.0/13",
    "104.24.0.0/14",
    "172.64.0.0/13",
    "131.0.72.0/22",
    "2400:cb00::/32",
    "2606:4700::/32",
    "2803:f800::/32",
    "2405:b500::/32",
    "2405:8100::/32",
    "2a06:98c0::/29",
    "2c0f:f248::/32",
)

DEFAULT_TRUSTED_PROXIES = LOOPBACK + RENDER_PRIVATE_NETWORK + CLOUDFLARE

Network = ipaddress.IPv4Network | ipaddress.IPv6Network


def validate_proxy_entries(entries: Iterable[str]) -> list[str]:
    """Return the entries stripped; reject ``*`` and anything that is not an IP or CIDR."""
    cleaned: list[str] = []
    for raw in entries:
        entry = raw.strip()
        if entry == "*":
            raise ValueError(
                "'*' would trust X-Forwarded-For from any client and let it choose its own IP; "
                "list the proxy addresses or networks instead."
            )
        try:
            ipaddress.ip_network(entry, strict=False)
        except ValueError:
            raise ValueError(f"{entry!r} is not an IP address or CIDR network.") from None
        cleaned.append(entry)
    return cleaned


class TrustedProxyMiddleware:
    """Rewrite ``scope["client"]`` from X-Forwarded-For when the peer is trusted.

    Logs one warning per process if a request carrying X-Forwarded-For comes
    from an untrusted peer: on a platform that only reaches the app through its
    proxy, that means the trusted list is missing the proxy's range, and every
    client would share the proxy's IP for rate limiting.
    """

    def __init__(self, app: ASGIApp, trusted: Sequence[str]) -> None:
        self._app = ProxyHeadersMiddleware(app, trusted_hosts=list(trusted))  # type: ignore[arg-type]
        self._networks: list[Network] = [ipaddress.ip_network(e, strict=False) for e in trusted]
        self._warned = False

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if not self._warned and scope["type"] == "http":
            self._warn_if_peer_untrusted(scope)
        await self._app(scope, receive, send)  # type: ignore[arg-type]

    def _warn_if_peer_untrusted(self, scope: Scope) -> None:
        client = scope.get("client")
        if not client or not any(name == b"x-forwarded-for" for name, _ in scope["headers"]):
            return
        try:
            peer = ipaddress.ip_address(client[0])
        except ValueError:  # not an IP (e.g. the test client)
            return
        if not any(peer in network for network in self._networks):
            self._warned = True
            logger.warning("proxy_peer_not_trusted", extra={"peer": client[0]})
