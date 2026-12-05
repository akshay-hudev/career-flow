"""Client IP resolution behind trusted reverse proxies.

Per-IP rate limits are only as good as the client IP they key on, and
X-Forwarded-For is partly written by the client. Two rules keep it honest:

1. The header is read only when the direct peer is a trusted proxy
   (``TRUSTED_PROXIES``). Anyone else's header is ignored and the peer
   address is used.
2. Which entry names the client depends on the proxy in front of the app
   (``FORWARDED_CLIENT_ENTRY``):

   - ``nearest-untrusted`` (default): proxies such as nginx and Cloudflare
     append the address they received the request from, so everything to the
     left may be forged. The client is the right-most entry that is not itself
     a trusted proxy.
   - ``first``: Render's edge puts the connecting client's address FIRST and
     keeps whatever the client sent after it. Measured on the live service on
     2026-12-05: a request sent with ``X-Forwarded-For: 203.0.113.7`` reached
     the app as ``<real client>, 203.0.113.7``, so the right-most rule would
     have picked the forged address. On Render the client is the first entry.

Trusting every peer and taking the first entry (uvicorn's
``--forwarded-allow-ips=*``) happens to match Render but is spoofable behind
any appending proxy, so settings reject ``*`` and the platform behaviour is
chosen explicitly instead.
"""

from __future__ import annotations

import ipaddress
import logging
from collections.abc import Iterable, Sequence
from typing import Literal

from starlette.types import ASGIApp, Receive, Scope, Send

ClientEntry = Literal["nearest-untrusted", "first"]

logger = logging.getLogger(__name__)

# Headers worth seeing when checking what a platform's proxy actually sends.
_DIAGNOSTIC_HEADERS = (
    b"x-forwarded-for",
    b"x-real-ip",
    b"true-client-ip",
    b"cf-connecting-ip",
    b"forwarded",
    b"x-forwarded-proto",
)

LOOPBACK = ("127.0.0.1", "::1")

# Render's load balancer reaches the service from its private network.
RENDER_PRIVATE_NETWORK = ("10.0.0.0/8",)

# Published at https://www.cloudflare.com/ips/ (checked 2026-12-05). Needed when
# Cloudflare appends its own address in front of an app it proxies directly.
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
                "'*' would honour X-Forwarded-For from any client and let it choose its own "
                "IP; list the proxy addresses or networks instead."
            )
        try:
            ipaddress.ip_network(entry, strict=False)
        except ValueError:
            raise ValueError(f"{entry!r} is not an IP address or CIDR network.") from None
        cleaned.append(entry)
    return cleaned


def _host_only(entry: str) -> str:
    """Drop a port from ``1.2.3.4:567`` or ``[2001:db8::1]:567``."""
    if entry.startswith("[") and "]" in entry:
        return entry[1 : entry.index("]")]
    if entry.count(":") == 1:
        return entry.split(":", 1)[0]
    return entry


class TrustedProxyMiddleware:
    """Set ``scope["client"]`` (and the scheme) from proxy headers sent by trusted peers."""

    def __init__(
        self,
        app: ASGIApp,
        trusted: Sequence[str],
        client_entry: ClientEntry = "nearest-untrusted",
        *,
        log_headers: bool = False,
    ) -> None:
        self.app = app
        self._networks: list[Network] = [ipaddress.ip_network(e, strict=False) for e in trusted]
        self._client_entry = client_entry
        self._log_headers = log_headers

    def is_trusted(self, host: str) -> bool:
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            return False
        return any(address in network for network in self._networks)

    def client_from(self, forwarded_for: str) -> str | None:
        entries = [_host_only(e.strip()) for e in forwarded_for.split(",") if e.strip()]
        if not entries:
            return None
        if self._client_entry == "first":
            return entries[0]
        for host in reversed(entries):
            if not self.is_trusted(host):
                return host
        return entries[0]  # every hop is a trusted proxy

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket"):
            peer = scope.get("client")
            if self._log_headers:
                # Every header line separately, in arrival order: some proxies add
                # a second X-Forwarded-For line instead of extending the first.
                logger.info(
                    "forwarding_headers",
                    extra={
                        "peer": peer[0] if peer else None,
                        "headers": [
                            f"{name.decode('latin-1')}: {value.decode('latin-1')}"
                            for name, value in scope["headers"]
                            if name in _DIAGNOSTIC_HEADERS
                        ],
                    },
                )
            if peer and self.is_trusted(peer[0]):
                headers = dict(scope["headers"])
                forwarded_for = b", ".join(
                    value for name, value in scope["headers"] if name == b"x-forwarded-for"
                )
                client = self.client_from(forwarded_for.decode("latin-1"))
                if client:
                    scope["client"] = (client, 0)
                proto = headers.get(b"x-forwarded-proto", b"").decode("latin-1").strip()
                if proto in ("http", "https"):
                    is_ws = scope["type"] == "websocket"
                    scope["scheme"] = proto.replace("http", "ws") if is_ws else proto
        await self.app(scope, receive, send)
