"""Route selected browser calls to the optional local observation and draft service."""
from __future__ import annotations

import os

import httpx
from fastapi import APIRouter, Request
from starlette.responses import JSONResponse, StreamingResponse

router = APIRouter(prefix="/api", tags=["frontend-observation"])
_MAX_BODY = 32_768
_GET = (
    "/docs/development-log", "/forecast/probabilistic", "/market/anomalies",
    "/market/asset-network", "/market/funding-history", "/market/historical-snapshot",
    "/market/orderbook/snapshot", "/market/pair-detail", "/market/regime",
    "/market/screener", "/research/experiments", "/strategy-builder/catalog",
    "/strategy-builder/sessions", "/stream/orderbook", "/stream/topology", "/topology/snapshot",
)
_POST = ("backtest", "diagnose", "modify", "parse", "reproduce", "validate")


async def _relay(request: Request, path: str, *, private: bool, stream: bool = False):
    port = os.getenv("SIGFORGE_OBSERVATION_PORT", "")
    if not port.isascii() or not port.isdecimal() or len(port) > 5 or not 1 <= int(port) <= 65_535:
        return JSONResponse({"error": "OBSERVATION_SERVICE_UNAVAILABLE"}, status_code=503)
    headers = {}
    if private:
        headers = {k: request.headers[k] for k in ("authorization", "x-api-key") if k in request.headers}
    body = bytearray()
    if request.method == "POST":
        async for chunk in request.stream():
            if len(body) + len(chunk) > _MAX_BODY:
                return JSONResponse({"error": "REQUEST_TOO_LARGE"}, status_code=413)
            body.extend(chunk)
        headers["content-type"] = request.headers.get("content-type", "application/json")

    timeout = httpx.Timeout(connect=2.0, read=60.0 if stream else 15.0, write=15.0, pool=5.0)
    client = httpx.AsyncClient(timeout=timeout, trust_env=False)
    try:
        req = client.build_request(request.method, f"http://127.0.0.1:{port}/api{path}",
                                   params=request.query_params.multi_items(), headers=headers, content=bytes(body))
        upstream = await client.send(req, stream=True)
    except BaseException as exc:
        await client.aclose()
        if isinstance(exc, httpx.HTTPError):
            return JSONResponse({"error": "OBSERVATION_UPSTREAM_UNAVAILABLE"}, status_code=502)
        raise

    forwarded = {key: upstream.headers[key] for key in
                 ("content-type", "cache-control", "x-accel-buffering", "x-sigforge-kernel-authority")
                 if key in upstream.headers}

    async def response_body():
        try:
            async for chunk in upstream.aiter_bytes():
                yield chunk
        except httpx.HTTPError:
            if stream:
                yield b"event: error\ndata: {\"error\":\"OBSERVATION_STREAM_INTERRUPTED\"}\n\n"
        finally:
            await upstream.aclose()
            await client.aclose()

    return StreamingResponse(response_body(), status_code=upstream.status_code, headers=forwarded)


def _handler(path: str):
    private = path.startswith("/strategy-builder/") or path == "/research/experiments"

    async def endpoint(request: Request):
        return await _relay(request, path, private=private, stream=path.startswith("/stream/"))

    return endpoint


@router.get("/strategy-builder/sessions/{session_id}")
async def session_detail(request: Request, session_id: str):
    if not 1 <= len(session_id) <= 64 or not session_id.isascii() or not all(
        c.isalnum() or c in "_-" for c in session_id
    ):
        return JSONResponse({"error": "INVALID_SESSION_ID"}, status_code=400)
    return await _relay(request, "/strategy-builder/sessions/" + session_id, private=True)


for _path in _GET:
    router.add_api_route(_path, _handler(_path), methods=["GET"], name=_path)
for _action in _POST:
    _path = "/strategy-builder/" + _action
    router.add_api_route(_path, _handler(_path), methods=["POST"], name=_path)
