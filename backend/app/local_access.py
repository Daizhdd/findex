"""Browser boundary for the loopback-only desktop app, plus scoped internal token for local MCP."""

from __future__ import annotations

import hmac
import re

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_LOOPBACK_HOST = re.compile(r"(?:127\.0\.0\.1|localhost|\[::1\])(?::([1-9][0-9]{0,4}))?")
INTERNAL_TOKEN_HEADER = "x-findex-internal-token"
_INTERNAL_TOKEN_PATHS = {"/api/agent/mcp-call"}


def _allowed(scope: Scope, internal_token: str | None = None) -> bool:
    # Check the listening address as well as Host. The Vite proxy preserves
    # the browser's original Host (and port), not the backend's socket port.
    server = scope.get("server")
    if not server or server[0] not in {"127.0.0.1", "localhost", "::1"}:
        return False
    headers = Headers(scope=scope)
    hosts = headers.getlist("host")
    if len(hosts) != 1:
        return False
    host = hosts[0].lower()
    match = _LOOPBACK_HOST.fullmatch(host)
    if not match or int(match[1] or 0) > 65535:
        return False

    expected = f"{scope['scheme']}://{host}"
    origins = headers.getlist("origin")
    sites = headers.getlist("sec-fetch-site")
    if origins and origins != [expected]:
        return False
    if sites and sites not in (["same-origin"], ["none"]):
        return False

    # Restrict internal loopback token exemption strictly to the MCP proxy endpoint.
    if internal_token and scope.get("path") in _INTERNAL_TOKEN_PATHS:
        supplied = headers.getlist(INTERNAL_TOKEN_HEADER)
        if len(supplied) == 1 and hmac.compare_digest(supplied[0], internal_token):
            return True

    # Navigations, images and media often have no Origin. Mutations need
    # affirmative same-origin evidence, even when the request has no body.
    return scope["method"] in {"GET", "HEAD"} or bool(origins) or sites == ["same-origin"]


class LocalAccessMiddleware:
    def __init__(self, app: ASGIApp, internal_token: str | None = None) -> None:
        self.app = app
        self.internal_token = internal_token

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if not _allowed(scope, self.internal_token):
            response = JSONResponse({"detail": "仅允许本机同源访问"}, status_code=403)
            await response(scope, receive, send)
            return

        async def send_local(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
                headers.setdefault("X-Frame-Options", "SAMEORIGIN")
                headers.setdefault("X-Content-Type-Options", "nosniff")
            await send(message)

        await self.app(scope, receive, send_local)
