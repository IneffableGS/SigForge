from __future__ import annotations

import hmac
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
)
# The /api frontend bridge is public for reads only; writes (kill switch,
# production-authorization issue/revoke, ...) need the key like every other protected path.
_PUBLIC_READ_PREFIXES = ("/api",)
# Bridge reads that need the key even for GET: signed read-only Binance
# account data, and the decision pipeline (CPU-heavy model runs that also
# write signal/forecast/evaluation records).
_SENSITIVE_READ_PREFIXES = (
    "/api/binance/account",
    "/api/binance/test-connection",
    "/api/decision/pipeline",
    # Masked, but still exposes SMTP user and recipient addresses.
    "/api/notifications",
    # Research copilot: session transcripts and the LLM-backed loop.
    "/api/copilot",
    # Persisted jobs: submitting runs the universe scan; job params, progress
    # and results are pipeline output.
    "/api/jobs",
    # Trade attribution: realized live PnL (USDT) per symbol / regime / alpha.
    "/api/attribution",
    # Experimental trader and account event stream: real-account positions, PnL, orders and fills.
    "/api/experimental",
    # Persisted event bus and decision ledger: forecasts, decisions, intents, order outcomes.
    "/api/audit",
)
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def _under(path: str, prefixes: tuple[str, ...]) -> bool:
    return any(path == prefix or path.startswith(f"{prefix}/") for prefix in prefixes)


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
        if _under(path, _PUBLIC_PREFIXES) or (
            request.method in _SAFE_METHODS
            and _under(path, _PUBLIC_READ_PREFIXES)
            and not _under(path.rstrip("/") or "/", _SENSITIVE_READ_PREFIXES)
        ):
            return await call_next(request)
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:].strip()
        else:
            token = request.headers.get("X-API-Key", "").strip()
        if not self._api_key or not hmac.compare_digest(token.encode(), self._api_key.encode()):
            return JSONResponse({"detail": "Unauthorized"}, status_code=401)
        return await call_next(request)


def install_api_auth(app, api_key: str | None = None, require_auth: bool = True) -> None:
    key = resolve_api_key() if api_key is None else api_key.strip()
    if key or require_auth:
        app.add_middleware(APIKeyMiddleware, api_key=key)
