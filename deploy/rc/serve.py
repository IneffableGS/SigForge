"""Loopback mTLS observer. No general API proxy, trading credentials or live services."""

import argparse
import json
import secrets
import ssl
import sys
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def observer(state: Path):
    from sigforge.api.app import create_app
    from sigforge.application.factory import build_paper_app
    from sigforge.core.config.settings import SigForgeSettings

    key = secrets.token_hex(32)
    harness = build_paper_app(
        data_dir=state / "paper",
        static_data=True,
        with_execution=False,
        with_memory=False,
        settings=SigForgeSettings(profile_role="analysis"),
    )
    paper = create_app(harness, api_key=key)
    ui = ROOT / "ui"

    async def index(request):
        return FileResponse(ui / "index.html", headers={"Cache-Control": "no-store"})

    async def report(request):
        name = request.path_params["name"]
        if name not in {"live.json", "campaign.json"}:
            return Response(status_code=404)
        path = state / "public" / name
        try:
            if path.resolve(strict=True) != path or not path.is_file():
                raise ValueError()
            with path.open("rb") as src:
                raw = src.read(2**20 + 1)
            if len(raw) > 2**20:
                raise ValueError()
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError()
            if name == "campaign.json":
                if (
                    data.get("authorizes_orders") is not False
                    or data.get("stat_kind") != "EXPLORATORY"
                ):
                    raise ValueError()
            elif set(data["symbols"]) != {"BTCUSDT", "ETHUSDT"}:
                raise ValueError()
            return JSONResponse(data, headers={"Cache-Control": "no-store"})
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            return Response(status_code=503)

    app = Starlette(
        routes=[
            Route("/ui/react/", index),
            Mount("/ui/react/assets", app=StaticFiles(directory=ui / "assets")),
            Route("/ui/react/observation/{name}", report),
        ]
    )

    async def gate(scope, receive, send):
        if scope["type"] != "http":
            return await app(scope, receive, send)
        if scope["method"] != "GET" or scope["query_string"]:
            return await Response(status_code=403)(scope, receive, send)
        if scope["path"] in ("/health", "/symbols"):
            # Forward only fixed paths with server-generated credentials.
            return await paper(
                {
                    **scope,
                    "headers": [
                        (b"host", b"127.0.0.1"),
                        (b"authorization", b"Bearer " + key.encode()),
                    ],
                },
                receive,
                send,
            )
        return await app(scope, receive, send)

    return gate


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("state", type=Path)
    state = parser.parse_args().state.resolve(strict=True)
    tls = state / "tls"
    uvicorn.run(
        observer(state),
        host="127.0.0.1",
        port=18371,
        proxy_headers=False,
        ws="none",
        access_log=False,
        limit_concurrency=32,
        ssl_certfile=str(tls / "server.crt"),
        ssl_keyfile=str(tls / "server.key"),
        ssl_ca_certs=str(tls / "clients.crt"),
        ssl_cert_reqs=ssl.CERT_REQUIRED,
    )
