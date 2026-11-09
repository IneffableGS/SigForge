"""Helpers that capture SigForge's external surface (CLI commands, HTTP routes,
offline GET responses) so refactors can be checked against golden snapshots.

Regenerate goldens only for an intended surface change:
    python scripts/dev/regen_characterization_golden.py
"""

from __future__ import annotations

import contextlib
import io
import re
from pathlib import Path
from typing import Any

API_KEY = "characterization-key"

# Read-only GET endpoints that answer offline with a static-data paper app.
# Network-backed endpoints (Binance REST incl. /api/binance/tickers and the
# signed read-only /api/binance/account, data-layers hub) are excluded.
OFFLINE_GET_PATHS = (
    "/health",
    "/ui/config",
    "/analysis/profiles",
    "/factor/registry",
    "/alerts/history",
    "/signals/summary",
    "/leaderboard",
    "/positions",
    "/trade/pending",
    "/pnl/summary",
    "/execution/whitelist",
    "/api/health",
    "/api/attribution/by-symbol",
    "/api/governance/status",
    "/api/governance/kill-switch/status",
    "/api/research/cost-model",
    "/api/research/datasets",
    "/api/research/runs",
    "/api/research/evidence",
    "/api/research/certification",
    "/api/simulation/execution-truths",
    "/api/simulation/economic-samples",
    "/api/simulation/research-intents",
    "/api/models",
    "/api/observability/metrics",
    "/api/observability/logs",
    "/api/binance/leverage-brackets",
    "/api/execution/risk-limits",
    "/api/notifications/config",
    "/api/baseline/manifest",
    "/api/baseline/verify",
    "/api/simulation/four-truths",
    "/api/simulation/ledger-state",
    "/api/simulation/paper/state",
    "/api/lifecycle/drift",
    "/api/lifecycle/decay",
    "/api/infra/jobs",
    "/api/research/pre-registered",
    "/api/models/experiments",
    "/api/copilot/skills",
    "/api/jobs",
    "/api/data-sources/health",
    "/api/regime/board",
)


def _usage_choices(text: str) -> list[str]:
    match = re.search(r"\{([^{}]+)\}", text)
    assert match, f"no subcommand choices in usage:\n{text[:500]}"
    return sorted(match.group(1).split(","))


def cli_commands() -> dict[str, list[str]]:
    """Top-level `sf` commands and `sf admin` subcommands, from --help output."""
    from sigforge.cli.main import main

    result: dict[str, list[str]] = {}
    for key, argv in (("sf", ["--help"]), ("sf admin", ["admin", "--help"])):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.suppress(SystemExit):
            main(argv)
        result[key] = _usage_choices(buf.getvalue())
    return result


def _build_app(data_dir: Path):
    from sigforge.api.app import create_app
    from sigforge.application.factory import build_paper_app

    return create_app(build_paper_app(data_dir=data_dir, static_data=True), api_key=API_KEY)


def api_routes(data_dir: Path) -> list[str]:
    """Every documented HTTP route as 'METHOD path' plus static mounts, sorted.

    Uses the OpenAPI schema rather than ``app.routes`` because newer FastAPI
    versions keep included routers as lazy private objects."""
    from starlette.routing import Mount

    app = _build_app(data_dir)
    rows = [
        f"{method.upper()} {path}"
        for path, operations in app.openapi()["paths"].items()
        for method in operations
    ]
    # /ui/react is mounted only when a local frontend/dist build exists.
    rows += [
        f"MOUNT {route.path}"
        for route in app.routes
        if isinstance(route, Mount) and route.path != "/ui/react"
    ]
    return sorted(rows)


def _shape(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: type(v).__name__ for k, v in sorted(value.items())}
    if isinstance(value, list):
        return [type(value[0]).__name__] if value else []
    return type(value).__name__


def probe_get_endpoints(data_dir: Path) -> dict[str, dict[str, Any]]:
    """Status code + top-level JSON shape for offline GET endpoints, with and
    without the API key."""
    from fastapi.testclient import TestClient

    app = _build_app(data_dir)
    probes: dict[str, dict[str, Any]] = {}
    with TestClient(app) as anon, TestClient(app, headers={"X-API-Key": API_KEY}) as authed:
        for path in OFFLINE_GET_PATHS:
            resp = authed.get(path)
            try:
                shape = _shape(resp.json())
            except ValueError:
                shape = "<non-json>"
            probes[path] = {
                "status": resp.status_code,
                "status_without_key": anon.get(path).status_code,
                "shape": shape,
            }
    return probes
