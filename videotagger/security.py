"""Schutz der lokalen API (Spezifikation 10).

- Host-Header nur 127.0.0.1 oder localhost (Schutz gegen DNS-Rebinding).
- Schreibende Aufrufe nur als JSON vom eigenen Ursprung (Origin-Header).
"""
from __future__ import annotations

from urllib.parse import urlsplit

from starlette.types import ASGIApp, Receive, Scope, Send
from starlette.responses import JSONResponse

from . import i18n

ALLOWED_HOSTS = {"127.0.0.1", "localhost"}
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _host_only(value: str) -> str:
    value = value.strip().lower()
    if value.startswith("["):
        return value.split("]")[0] + "]"
    return value.rsplit(":", 1)[0] if ":" in value else value


class LocalOnlyMiddleware:
    def __init__(self, app: ASGIApp, port: int):
        self.app = app
        self.port = port

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        host = headers.get("host", "")
        if _host_only(host) not in ALLOWED_HOSTS:
            await JSONResponse({"error": i18n.t("errors.host_forbidden")}, status_code=403)(scope, receive, send)
            return
        if scope["method"] in WRITE_METHODS:
            origin = headers.get("origin")
            ctype = headers.get("content-type", "").split(";")[0].strip().lower()
            if not origin or not self._same_origin(origin, host):
                await JSONResponse({"error": i18n.t("errors.origin_forbidden")}, status_code=403)(scope, receive, send)
                return
            has_body = headers.get("content-length", "0") != "0" or "transfer-encoding" in headers
            if has_body and ctype != "application/json":
                await JSONResponse({"error": i18n.t("errors.json_only")}, status_code=415)(scope, receive, send)
                return
        await self.app(scope, receive, send)

    @staticmethod
    def _same_origin(origin: str, host: str) -> bool:
        parts = urlsplit(origin)
        if parts.scheme != "http" or (parts.hostname or "") not in ALLOWED_HOSTS:
            return False
        return parts.netloc.lower() == host.strip().lower()
