from __future__ import annotations

import os

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

_PUBLIC_PREFIXES = (
    "/health",
    "/metrics",
    "/ui",
    "/docs",
    "/openapi.json",
    "/redoc",
    # Feishu callbacks cannot carry the SigForge API key; the endpoint performs
    # its own fail-closed signature/token verification.
    "/feishu/callback",
    "/api",
)


def resolve_api_key() -> str:
    return os.getenv("SIGFORGE_API_KEY", "").strip()


class APIKeyMiddleware(BaseHTTPMiddleware):
    """Bearer / X-API-Key gate. Default-deny: without a configured key every
    non-public path returns 401."""

    def __init__(self, app, api_key: str = "") -> None:
        super().__init__(app)
        self._api_key = api_key

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if any(path == prefix or path.startswith(f"{prefix}/") for prefix in _PUBLIC_PREFIXES):
            return await call_next(request)
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:].strip()
        else:
            token = request.headers.get("X-API-Key", "").strip()
        if not self._api_key or token != self._api_key:
            return JSONResponse({"detail": "Unauthorized"}, status_code=401)
        return await call_next(request)


def install_api_auth(app, api_key: str | None = None, require_auth: bool = True) -> None:
    key = resolve_api_key() if api_key is None else api_key.strip()
    if key or require_auth:
        app.add_middleware(APIKeyMiddleware, api_key=key)
