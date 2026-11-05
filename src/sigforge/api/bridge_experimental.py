"""Read-only bridge of the experimental trader and the account event stream (owner 2026-11-05: "增加对应的
前端页面"; HG-EXEC-INFRA-1105 1a / 1e; EXPERIMENTAL-LIVE-2026-11-04).

* ``GET /api/experimental/overview`` -- per environment (demo, mainnet): the trader's ``status.json``,
  the ``STOP`` file, the last unattended run, the account event stream status and the account's fee
  rates; plus the signed scope (exception id, expiry, caps).
* ``GET /api/experimental/{env}/orders`` -- ``ledger.jsonl``, newest first, with the outcome of each
  order (``FILLED`` / ``ERROR`` / ``SKIPPED`` / the venue status).
* ``GET /api/experimental/{env}/runs`` -- ``unattended_runs.jsonl``, newest first.
* ``GET /api/experimental/{env}/fills`` -- the account event journal's fills, newest first, and the
  markout summary when ``markouts.json`` exists.

Reads only: no order path, no venue call, and a read never creates a file or a store. Missing data is
``None`` / an empty list, never a default. Real-account data, so every GET needs the API key
(``api/auth.py``).
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request

from sigforge.api.workspace import workspace_data_dir

router = APIRouter(prefix="/api", tags=["frontend-bridge-experimental"])

ENVIRONMENTS = ("demo", "mainnet")
SCOPE_PATH = Path("docs/governance/2026-11-04-experimental-live-exception.json")
_ROOT = Path(__file__).resolve().parents[3]
_SCOPE_FIELDS = ("exception_id", "approved_by", "approved_at", "expires_at", "environments", "rule", "equity_usdt",
                 "gross_cap_usdt", "per_symbol_cap_usdt", "symbol_leverage", "margin_type", "excluded_symbols",
                 "cumulative_stop_usdt", "mainnet_requires_owner_approval_per_rebalance")
_FILL_COLUMNS = ("symbol", "trade_id", "order_id", "client_order_id", "side", "position_side", "qty", "price",
                 "commission", "commission_asset", "maker", "realized_pnl", "trade_ms", "source")


def _data_dir(request: Request) -> Path:
    data_dir = workspace_data_dir(request)  # where the experimental trader writes, not the runtime store
    if data_dir is None:
        raise HTTPException(status_code=503, detail="EXPERIMENTAL_DATA_DIR_MISSING")
    return data_dir


def _env(env: str) -> str:
    if env not in ENVIRONMENTS:
        raise HTTPException(status_code=404, detail=f"UNKNOWN_ENVIRONMENT: {env}")
    return env


def _json(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _jsonl(path: Path) -> list[dict[str, Any]]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    rows = []
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def _base(**payload: Any) -> dict[str, Any]:
    return {"trading_authority": False, "source": "experimental_live / account_events (read-only)", **payload}


def _scope() -> dict[str, Any] | None:
    raw = _json(_ROOT / SCOPE_PATH)
    return None if raw is None else {k: raw.get(k) for k in _SCOPE_FIELDS} | {"path": SCOPE_PATH.as_posix()}


def _order_row(row: dict[str, Any]) -> dict[str, Any]:
    order = row.get("order") or {}
    ack = row.get("ack") or {}
    if row.get("error"):
        outcome, detail = "ERROR", row["error"]
    elif row.get("skipped"):
        outcome, detail = "SKIPPED", row["skipped"]
    else:
        outcome, detail = str(ack.get("status") or "UNKNOWN"), None
    return {"at": row.get("at"), "client_order_id": row.get("client_order_id"), "symbol": order.get("symbol"),
            "side": order.get("side"), "quantity": order.get("quantity"), "purpose": order.get("purpose"),
            "notional_usdt": order.get("notional_usdt"), "reduce_only": order.get("reduce_only"),
            "outcome": outcome, "detail": detail, "executed_qty": ack.get("executedQty"),
            "avg_price": ack.get("avgPrice") or None, "exchange_order_id": ack.get("orderId")}


@router.get("/experimental/overview")
async def experimental_overview(request: Request) -> dict[str, Any]:
    data = _data_dir(request)
    accounts = []
    for env in ENVIRONMENTS:
        sd, ae = data / "experimental_live" / env, data / "account_events" / env
        status = _json(sd / "status.json")
        runs = _jsonl(sd / "unattended_runs.jsonl")
        accounts.append({"env": env, "status": status, "state": _json(sd / "state.json"),
                         "stop_file": (sd / "STOP").exists(),
                         "last_unattended_run": runs[-1] if runs else None,
                         "account_events": _json(ae / "status.json"),
                         "commission_rates": _json(ae / "commission_rates.json")})
    return _base(scope=_scope(), accounts=accounts)


@router.get("/experimental/{env}/orders")
async def experimental_orders(request: Request, env: str, limit: int = Query(200, ge=1, le=2000)) -> dict[str, Any]:
    rows = _jsonl(_data_dir(request) / "experimental_live" / _env(env) / "ledger.jsonl")
    return _base(env=env, orders=[_order_row(r) for r in reversed(rows)][:limit], total=len(rows))


@router.get("/experimental/{env}/runs")
async def experimental_runs(request: Request, env: str, limit: int = Query(100, ge=1, le=2000)) -> dict[str, Any]:
    rows = _jsonl(_data_dir(request) / "experimental_live" / _env(env) / "unattended_runs.jsonl")
    return _base(env=env, runs=list(reversed(rows))[:limit], total=len(rows))


@router.get("/experimental/{env}/fills")
async def experimental_fills(request: Request, env: str, limit: int = Query(200, ge=1, le=5000)) -> dict[str, Any]:
    ae = _data_dir(request) / "account_events" / _env(env)
    db = ae / "account_events.db"
    fills: list[dict[str, Any]] = []
    if db.exists():
        with closing(sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)) as conn:
            cur = conn.execute(f"SELECT {', '.join(_FILL_COLUMNS)} FROM fills ORDER BY trade_ms DESC LIMIT ?",
                               (limit,))
            fills = [dict(zip(_FILL_COLUMNS, r)) | {"maker": bool(r[10])} for r in cur]
    markouts = _json(ae / "markouts.json")
    return _base(env=env, fills=fills, markout_summary=(markouts or {}).get("summary"),
                 markout_reference=(markouts or {}).get("reference"))
