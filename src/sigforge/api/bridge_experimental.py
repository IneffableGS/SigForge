"""Read-only bridge of the experimental trader and the account event stream (owner 2026-11-05: "增加对应的
前端页面"; HG-EXEC-INFRA-1105 1a / 1e; EXPERIMENTAL-LIVE-2026-11-04).

* ``GET /api/experimental/overview`` -- per environment (demo, mainnet): the trader's ``status.json``,
  the ``STOP`` / ``STOP_UNATTENDED`` / ``STOP_S4`` markers, the monitor's ``monitor_health.json``, the last
  unattended run, the account event stream status and the account's fee rates; plus the signed scope
  (exception id, expiry, caps and the unattended envelope).
* ``GET /api/experimental/{env}/orders`` -- ``ledger.jsonl``, newest first, with the outcome of each
  order (``FILLED`` / ``ERROR`` / ``SKIPPED`` / the venue status).
* ``GET /api/experimental/{env}/runs`` -- ``unattended_runs.jsonl``, newest first.
* ``GET /api/experimental/{env}/plans/{plan_id}`` -- one saved plan: target book, planned orders, notes, expiry.
* ``GET /api/experimental/{env}/fills`` -- the account event journal's fills, newest first, and the
  markout summary when ``markouts.json`` exists.
* ``GET /api/experimental/{env}/strategies`` -- (CHG-2026-11-050) each strategy the signed scope declares for
  the environment (tier there, start day, its kind, evidence path, expectation and own risk parameters as the scope
  writes them, its virtual attribution, its ladder row), S1's exits inside the week
  (each level, exchange-side or by the monitor, open or how it closed), the S4 events and its last run, and how
  the routes to the venue fared over the last 24 hours of monitor runs.

Reads only: no order path, no venue call, and a read never creates a file or a store. Missing data is
``None`` / an empty list, never a default. Real-account data, so every GET needs the API key
(``api/auth.py``).
"""
from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from datetime import date, datetime, timezone

from fastapi import APIRouter, HTTPException, Query, Request

from sigforge.api.workspace import workspace_data_dir
from sigforge.application import experimental_live as xl
from sigforge.application import sleeves as sl

router = APIRouter(prefix="/api", tags=["frontend-bridge-experimental"])

ENVIRONMENTS = ("demo", "mainnet")
SCOPE_PATH = xl.SCOPE_PATH  # the signed scope in force (the 2026-11-04 file is the superseded record)
_ROOT = Path(__file__).resolve().parents[3]
_SCOPE_FIELDS = ("exception_id", "approved_by", "approved_at", "expires_at", "environments", "rule", "equity_usdt",
                 "gross_cap_usdt", "per_symbol_cap_usdt", "symbol_leverage", "margin_type", "excluded_symbols",
                 "cumulative_stop_usdt", "mainnet_requires_owner_approval_per_rebalance",
                 # the unattended envelope (HG-UNATTENDED-1105): what an unattended run may do before it refuses
                 "mainnet_unattended", "unattended_requires_prior_attended_rebalance", "warning_loss_usdt",
                 "max_run_notional_usdt", "max_run_orders", "max_price_deviation", "consecutive_failure_limit",
                 "monitor_max_age_minutes", "margin_buffer", "plan_ttl_minutes",
                 # HG-EXP-KILL-1110 (CHG-2026-11-064): the backend Kill Switch store new risk obeys; each account's
                 # status carries what the trader last read there (``status.kill_switch``)
                 "kill_switch")
# Stop markers in the state directory (scripts/ops/experimental_trader.py): STOP refuses new risk, STOP_UNATTENDED
# is the two-failure circuit breaker of unattended runs, STOP_S4 stops the event strategy; the owner removes them.
_STOP_UNATTENDED, _STOP_S4, _MONITOR_HEALTH = "STOP_UNATTENDED", "STOP_S4", "monitor_health.json"
# A strategy's own parameters copied from its scope entry (the owner's funding record stays in the scope file).
_EXIT_FIELDS = ("environments", "legs", "stop_sigma", "take_sigma", "exchange_environments")
# A weekly book states its expectation per week, an event strategy per event (each as the scope writes it).
_EXPECTATION_FIELDS = ("weekly_return", "weekly_std", "event_return", "event_std", "source")
_EVENT_FIELDS = ("notional_usdt", "max_concurrent", "hold_days", "short_leverage", "hedge_symbol", "hedge_leverage",
                 "entry_late_days", "min_wallet_usdt", "warning_loss_usdt", "active_from")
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


def _fill_metrics_by_order(sd: Path, ae: Path) -> dict[str, dict[str, Any]]:
    """Aggregate realized PnL, USDT fees and avg fill price per ``client_order_id`` from ``account_events.db``."""
    db = ae / "account_events.db"
    if not db.exists():
        return {}
    ledger = _jsonl(sd / "ledger.jsonl")
    by_order_id = {
        str((r.get("ack") or {}).get("orderId")): str(r.get("client_order_id") or "")
        for r in ledger
        if isinstance(r, dict) and r.get("ack")
    }
    try:
        with closing(sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)) as conn:
            rows = conn.execute(
                "SELECT order_id, client_order_id, qty, price, commission, commission_asset, realized_pnl FROM fills"
            ).fetchall()
    except sqlite3.Error:
        return {}

    agg: dict[str, dict[str, float]] = {}
    for oid, raw_cid, qty_raw, px_raw, comm_raw, comm_asset, pnl_raw in rows:
        cid = str(raw_cid or "") or by_order_id.get(str(oid or ""), "")
        if not cid:
            continue
        bucket = agg.setdefault(cid, {"pnl": 0.0, "fee": 0.0, "qty": 0.0, "notional": 0.0, "fills": 0.0})
        q = _num(qty_raw)
        p = _num(px_raw)
        bucket["pnl"] += _num(pnl_raw)
        if str(comm_asset or "").upper() == "USDT":
            bucket["fee"] += _num(comm_raw)
        if q > 0 and p > 0:
            bucket["qty"] += q
            bucket["notional"] += q * p
        bucket["fills"] += 1.0

    out: dict[str, dict[str, Any]] = {}
    for cid, b in agg.items():
        pnl = round(b["pnl"], 6)
        fee = round(b["fee"], 6)
        out[cid] = {
            "realized_pnl_usdt": pnl,
            "fee_usdt": fee,
            "net_pnl_usdt": round(pnl - fee, 6),
            "avg_fill_price": f"{b['notional'] / b['qty']:.6g}" if b["qty"] > 0 else None,
        }
    return out


def _order_row(row: dict[str, Any], fill_map: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    order = row.get("order") or {}
    ack = row.get("ack") or {}
    if row.get("error"):
        outcome, detail = "ERROR", row["error"]
    elif row.get("skipped"):
        outcome, detail = "SKIPPED", row["skipped"]
    else:
        outcome, detail = str(ack.get("status") or "UNKNOWN"), None
    cid = str(row.get("client_order_id") or "")
    fm = (fill_map or {}).get(cid)
    raw_avg = ack.get("avgPrice") or None
    avg_price = fm["avg_fill_price"] if ((not raw_avg or _num(raw_avg) == 0.0) and fm and fm.get("avg_fill_price")) else raw_avg
    return {"at": row.get("at"), "client_order_id": row.get("client_order_id"), "symbol": order.get("symbol"),
            "side": order.get("side"), "quantity": order.get("quantity"), "purpose": order.get("purpose"),
            "notional_usdt": order.get("notional_usdt"), "reduce_only": order.get("reduce_only"),
            "outcome": outcome, "detail": detail, "executed_qty": ack.get("executedQty"),
            "avg_price": avg_price, "exchange_order_id": ack.get("orderId"),
            "realized_pnl_usdt": fm["realized_pnl_usdt"] if fm else None,
            "fee_usdt": fm["fee_usdt"] if fm else None,
            "net_pnl_usdt": fm["net_pnl_usdt"] if fm else None}


def _liquidation_risk(
    status: dict[str, Any] | None,
    scope: dict[str, Any] | None,
    sd: Path,
) -> dict[str, Any] | None:
    """Isolated-margin liquidation buffer & notional utilization computed strictly from observed position/sleeve files."""
    if not isinstance(status, dict) or not isinstance(scope, dict):
        return None
    positions = status.get("positions")
    if not isinstance(positions, list):
        return None
    sleeves = _json(sd / "sleeves.json") or {}
    mark_ref: dict[str, float] = {}
    target_ref: dict[str, float] = {}
    for entry in sleeves.values() if isinstance(sleeves, dict) else ():
        if isinstance(entry, dict):
            for s, px in (entry.get("marks") or {}).items():
                if _num(px) > 0:
                    mark_ref[str(s)] = _num(px)
            for s, tgt in (entry.get("targets") or {}).items():
                target_ref[str(s)] = target_ref.get(str(s), 0.0) + _num(tgt)
    scope_lev = max(1, int(scope.get("symbol_leverage") or 3))
    equity = _num(scope.get("equity_usdt"))
    per_pos: list[dict[str, Any]] = []
    total_notional = 0.0
    total_margin = 0.0
    min_liq_dist_pct: float | None = None
    for p in positions:
        if not isinstance(p, dict):
            continue
        sym = str(p.get("symbol") or "")
        amt = _num(p.get("amount"))
        if not sym or amt == 0:
            continue
        mark = _num(p.get("mark_price")) or mark_ref.get(sym, 0.0)
        liq_px = _num(p.get("liquidation_price"))
        lev = int(p.get("leverage") or scope_lev) or scope_lev
        notional = abs(amt) * mark if mark > 0 else abs(target_ref.get(sym, 0.0))
        iso_margin = _num(p.get("isolated_margin")) or (notional / lev if notional > 0 else 0.0)
        dist_pct: float | None = None
        if mark > 0 and liq_px > 0:
            dist_pct = abs(liq_px - mark) / mark * 100.0
        elif lev > 0:
            # Conservative isolated margin cushion estimate when exchange liquidationPrice wasn't snapshotted:
            # 1 / leverage minus 0.5% standard Binance futures maintenance margin rate floor.
            dist_pct = max(0.0, (1.0 / lev - 0.005) * 100.0)
        if dist_pct is not None:
            min_liq_dist_pct = dist_pct if min_liq_dist_pct is None else min(min_liq_dist_pct, dist_pct)
        total_notional += notional
        total_margin += iso_margin
        per_pos.append({
            "symbol": sym,
            "side": "LONG" if amt > 0 else "SHORT",
            "notional_usdt": round(notional, 2),
            "isolated_margin_usdt": round(iso_margin, 2),
            "leverage": lev,
            "mark_price": mark if mark > 0 else None,
            "liquidation_price": liq_px if liq_px > 0 else None,
            "est_liq_distance_pct": round(dist_pct, 2) if dist_pct is not None else None,
        })
    util_pct = (total_margin / equity * 100.0) if equity > 0 else None
    per_pos.sort(key=lambda r: (r["est_liq_distance_pct"] if r["est_liq_distance_pct"] is not None else 999.0, -r["notional_usdt"]))
    risk_level = "safe"
    if min_liq_dist_pct is not None and min_liq_dist_pct < 12.0:
        risk_level = "critical"
    elif (min_liq_dist_pct is not None and min_liq_dist_pct < 22.0) or (util_pct is not None and util_pct > 70.0):
        risk_level = "elevated"
    return {
        "margin_type": scope.get("margin_type") or "ISOLATED",
        "scope_leverage": scope_lev,
        "positions_count": len(per_pos),
        "total_notional_usdt": round(total_notional, 2),
        "total_isolated_margin_usdt": round(total_margin, 2),
        "margin_utilization_pct": round(util_pct, 2) if util_pct is not None else None,
        "min_liq_distance_pct": round(min_liq_dist_pct, 2) if min_liq_dist_pct is not None else None,
        "risk_level": risk_level,
        "positions": per_pos,
    }


def _rebalance_drift(status: dict[str, Any] | None, scope: dict[str, Any] | None, sd: Path) -> dict[str, Any] | None:
    """Compare current observed position notionals vs combined active sleeve targets (drift % check)."""
    sleeves = _json(sd / "sleeves.json")
    if not isinstance(sleeves, dict) or not isinstance(scope, dict):
        return None
    target_books = {str(sid): dict((entry or {}).get("targets") or {})
                    for sid, entry in sleeves.items()
                    if isinstance(entry, dict) and not entry.get("stopped")}
    targets = sl.combine(target_books)
    if not targets:
        return None
    mark_ref: dict[str, float] = {}
    for entry in sleeves.values():
        if isinstance(entry, dict):
            for s, px in (entry.get("marks") or {}).items():
                if _num(px) > 0:
                    mark_ref[str(s)] = _num(px)
    current: dict[str, float] = {}
    for p in (status or {}).get("positions") or []:
        if not isinstance(p, dict):
            continue
        sym = str(p.get("symbol") or "")
        amt = _num(p.get("amount"))
        px = _num(p.get("mark_price")) or mark_ref.get(sym, 0.0)
        if sym and amt != 0 and px > 0:
            current[sym] = current.get(sym, 0.0) + amt * px
    return sl.evaluate_rebalance_drift(current, targets, gross_cap_usdt=_num(scope.get("gross_cap_usdt")))


@router.get("/experimental/overview")
async def experimental_overview(request: Request) -> dict[str, Any]:
    data = _data_dir(request)
    scope = _scope()
    accounts = []
    for env in ENVIRONMENTS:
        sd, ae = data / "experimental_live" / env, data / "account_events" / env
        status = _json(sd / "status.json")
        runs = _jsonl(sd / "unattended_runs.jsonl")
        accounts.append({"env": env, "status": status, "state": _json(sd / "state.json"),
                         "stop_file": (sd / "STOP").exists(),
                         "stop_unattended_file": (sd / _STOP_UNATTENDED).exists(),
                         "stop_s4_file": (sd / _STOP_S4).exists(),
                         "monitor_health": _json(sd / _MONITOR_HEALTH),
                         "last_unattended_run": runs[-1] if runs else None,
                         "account_events": _json(ae / "status.json"),
                         "commission_rates": _json(ae / "commission_rates.json"),
                         "liquidation_risk": _liquidation_risk(status, scope, sd)})
    return _base(scope=scope, accounts=accounts)


@router.get("/experimental/{env}/orders")
async def experimental_orders(request: Request, env: str, limit: int = Query(200, ge=1, le=2000)) -> dict[str, Any]:
    data, e = _data_dir(request), _env(env)
    sd, ae = data / "experimental_live" / e, data / "account_events" / e
    rows = _jsonl(sd / "ledger.jsonl")
    fill_map = _fill_metrics_by_order(sd, ae)
    return _base(env=e, orders=[_order_row(r, fill_map) for r in reversed(rows)][:limit], total=len(rows))


@router.get("/experimental/{env}/runs")
async def experimental_runs(request: Request, env: str, limit: int = Query(100, ge=1, le=2000)) -> dict[str, Any]:
    data, e = _data_dir(request), _env(env)
    sd, ae = data / "experimental_live" / e, data / "account_events" / e
    rows = _jsonl(sd / "unattended_runs.jsonl")
    fill_map = _fill_metrics_by_order(sd, ae)
    enriched: list[dict[str, Any]] = []
    for r in reversed(rows):
        entry = dict(r)
        plan_id = entry.get("plan_id")
        if plan_id and fill_map:
            pat = re.compile(rf"-{re.escape(str(plan_id))}-\d+$")
            matched = [fm for cid, fm in fill_map.items() if pat.search(cid)]
            if matched:
                pnl = round(sum(float(m["realized_pnl_usdt"]) for m in matched), 6)
                fee = round(sum(float(m["fee_usdt"]) for m in matched), 6)
                entry["realized_pnl_usdt"] = pnl
                entry["fee_usdt"] = fee
                entry["net_pnl_usdt"] = round(pnl - fee, 6)
        enriched.append(entry)
    return _base(env=e, runs=enriched[:limit], total=len(rows))


_PLAN_ID = re.compile(r"[0-9A-Za-z_-]{1,40}")
_PLAN_FIELDS = ("plan_id", "env", "created_at", "expires_at", "hedge", "opens", "targets_usdt", "orders", "notes",
                "unattended", "sleeve_targets", "sleeves_halted")


@router.get("/experimental/{env}/plans/{plan_id}")
async def experimental_plan(request: Request, env: str, plan_id: str) -> dict[str, Any]:
    """One saved rebalance plan (``plans/<id>.json``): the target book in USDT, the orders it planned, the notes
    on targets it did not order and its expiry. 404 when the plan was never saved."""
    if not _PLAN_ID.fullmatch(plan_id):
        raise HTTPException(status_code=422, detail=f"INVALID_PLAN_ID: {plan_id}")
    body = _json(_data_dir(request) / "experimental_live" / _env(env) / "plans" / f"{plan_id}.json")
    if not isinstance(body, dict):
        raise HTTPException(status_code=404, detail=f"PLAN_NOT_FOUND: {plan_id}")
    return _base(env=env, plan={k: body.get(k) for k in _PLAN_FIELDS})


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


_ATTRIBUTION_COLUMNS = ("symbol", "order_id", "client_order_id", "side", "qty", "price", "commission",
                        "commission_asset", "realized_pnl", "trade_ms")


def _num(value: Any) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return 0.0
    return out if out == out else 0.0  # NaN -> 0


def _attribution(sd: Path, ae: Path, prefix: str) -> dict[str, Any]:
    """The account's real fills, attributed to the book that placed them (CHG-2026-11-063).

    ``weekly_book``: the trader's weekly rebalances and their exits (S1 and S2 trade one net order per contract, so a
    fill cannot be split between them; their split is the trader's virtual attribution); ``event``: contracts the event
    strategy's orders touched (client order ids ``<prefix>-s4``); ``other``: fills of orders the trader did not place.
    A fill without a client order id (REST backfill) is tied to the ledger by its exchange order id. Realized PnL is
    Binance's per fill (closing fills); fees count in USDT only; funding and open positions are not included."""
    db = ae / "account_events.db"
    if not db.exists():
        return {"totals": None, "by_book": [], "by_symbol": [], "since_ms": None, "until_ms": None}
    ledger = [r for r in _jsonl(sd / "ledger.jsonl") if r.get("ack")]
    by_order = {str((r.get("ack") or {}).get("orderId")): str(r.get("client_order_id") or "") for r in ledger}
    event_symbols = {str((r.get("order") or {}).get("symbol")) for r in ledger
                     if str(r.get("client_order_id") or "").startswith(f"{prefix}-s4")}
    with closing(sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)) as conn:
        fills = [dict(zip(_ATTRIBUTION_COLUMNS, row))
                 for row in conn.execute(f"SELECT {', '.join(_ATTRIBUTION_COLUMNS)} FROM fills ORDER BY trade_ms")]
    symbols: dict[str, dict[str, Any]] = {}
    other_fee_fills = 0
    for f in fills:
        cid = str(f["client_order_id"] or "") or by_order.get(str(f["order_id"]), "")
        sym = str(f["symbol"])
        book = ("event" if sym in event_symbols else "weekly_book") if cid.startswith(f"{prefix}-") else "other"
        row = symbols.setdefault(sym, {"symbol": sym, "book": book, "fills": 0, "buy_qty": 0.0, "sell_qty": 0.0,
                                       "notional_usdt": 0.0, "realized_pnl_usdt": 0.0, "fees_usdt": 0.0,
                                       "last_ms": None})
        if book != "other":
            row["book"] = book  # a contract the trader traded belongs to its book
        qty, price = _num(f["qty"]), _num(f["price"])
        row["fills"] += 1
        row["buy_qty" if str(f["side"]).upper() == "BUY" else "sell_qty"] += qty
        row["notional_usdt"] += qty * price
        row["realized_pnl_usdt"] += _num(f["realized_pnl"])
        if str(f["commission_asset"] or "").upper() == "USDT":
            row["fees_usdt"] += _num(f["commission"])
        else:
            other_fee_fills += 1
        row["last_ms"] = f["trade_ms"]
    rows = []
    for row in symbols.values():
        for key in ("buy_qty", "sell_qty", "notional_usdt", "realized_pnl_usdt", "fees_usdt"):
            row[key] = round(row[key], 6)
        row["net_usdt"] = round(row["realized_pnl_usdt"] - row["fees_usdt"], 6)
        rows.append(row)
    rows.sort(key=lambda r: (-abs(r["net_usdt"]), r["symbol"]))

    def _sum(items: list[dict[str, Any]], key: str) -> float:
        return round(sum(r[key] for r in items), 6)

    books = []
    for book in ("weekly_book", "event", "other"):
        mine = [r for r in rows if r["book"] == book]
        if mine:
            books.append({"book": book, "symbols": sorted(r["symbol"] for r in mine),
                          "fills": sum(r["fills"] for r in mine), "notional_usdt": _sum(mine, "notional_usdt"),
                          "realized_pnl_usdt": _sum(mine, "realized_pnl_usdt"), "fees_usdt": _sum(mine, "fees_usdt"),
                          "net_usdt": _sum(mine, "net_usdt")})
    totals = None if not fills else {
        "fills": len(fills), "notional_usdt": _sum(rows, "notional_usdt"),
        "realized_pnl_usdt": _sum(rows, "realized_pnl_usdt"), "fees_usdt": _sum(rows, "fees_usdt"),
        "net_usdt": _sum(rows, "net_usdt"), "other_fee_fills": other_fee_fills}
    return {"totals": totals, "by_book": books, "by_symbol": rows,
            "since_ms": fills[0]["trade_ms"] if fills else None, "until_ms": fills[-1]["trade_ms"] if fills else None}


@router.get("/experimental/{env}/attribution")
async def experimental_attribution(request: Request, env: str) -> dict[str, Any]:
    data = _data_dir(request)
    prefix = str((_json(_ROOT / SCOPE_PATH) or {}).get("client_order_prefix") or "sfx")
    view = _attribution(data / "experimental_live" / _env(env), data / "account_events" / env, prefix)
    return _base(env=env, **view,
                 notes="realized PnL per Binance fill; fees in USDT only; funding and open positions not included")


ROUTE_RUNS = 288  # the last 24 hours of 5-minute monitor runs


def _strategies(raw: dict[str, Any], env: str, sd: Path) -> list[dict[str, Any]]:
    try:
        specs = [s for s in sl.parse_sleeves(raw.get("sleeves")) if env in s.environments]
    except (KeyError, TypeError, ValueError):
        return []
    state = _json(sd / "sleeves.json") or {}
    ladder = {r.get("id"): r for r in ((_json(sd / "ladder_report.json") or {}).get("strategies") or [])}
    raw_by_id = {str(r.get("id")): r for r in raw.get("sleeves") or [] if isinstance(r, dict)}
    today = datetime.now(timezone.utc).date()
    out = []
    for s in specs:
        entry = state.get(s.id) or {}
        start = (s.active_from or {}).get(env)
        own = raw_by_id.get(s.id) or {}
        expectation = own.get("expectation") if isinstance(own.get("expectation"), dict) else None
        out.append({"id": s.id, "rule": s.rule, "tier": int((s.tiers or {}).get(env, s.tier)),
                    "equity_usdt": s.equity_usdt, "stop_usdt": s.stop_usdt, "active_from": start,
                    "active": not start or today >= date.fromisoformat(start),
                    # what the strategy is and where it came from (the signed scope, verbatim; absent is None)
                    "kind": "event" if s.event else "weekly_book",
                    "environments": list(s.environments),
                    "evidence": own.get("evidence") if isinstance(own.get("evidence"), str) else None,
                    "expectation": None if expectation is None else {
                        k: expectation.get(k) for k in _EXPECTATION_FIELDS},
                    "gross_cap_usdt": s.gross_cap_usdt, "max_gross_usdt": s.max_gross_usdt,
                    "target_annual_vol": s.target_annual_vol,
                    "risk_multiplier": s.risk_multiplier if s.target_annual_vol is not None else None,
                    "excluded_symbols": list(s.excluded_symbols),
                    "requires_demo_promotable": list(s.requires_demo_promotable),
                    "exits": None if not s.exits else {k: s.exits.get(k) for k in _EXIT_FIELDS},
                    "event": None if not s.event else {k: s.event.get(k) for k in _EVENT_FIELDS},
                    "virtual": None if not entry else {
                        "cum_pnl_usdt": entry.get("cum_pnl_usdt"), "stopped": bool(entry.get("stopped")),
                        "last_at": entry.get("last_at"),
                        "gross_usdt": sum(abs(float(v)) for v in (entry.get("targets") or {}).values())},
                    "ladder": ladder.get(s.id)})
    return out


def _exits(sd: Path) -> dict[str, Any] | None:
    state = _json(sd / "s1_exits.json")
    if not state:
        return None
    placed, done = state.get("orders") or {}, state.get("done") or {}
    levels = [{"symbol": sym, "side": lv.get("side"), "entry": lv.get("entry"), "stop": lv.get("stop"),
               "take": lv.get("take"), "notional_usdt": lv.get("notional"), "sigma_w": lv.get("sigma_w"),
               "mode": "exchange" if sym in placed else "monitor",
               "state": (done.get(sym) or {}).get("kind") or "open", "closed_mark": (done.get(sym) or {}).get("mark")}
              for sym, lv in sorted((state.get("levels") or {}).items())]
    return {"set_at": state.get("set_at"), "levels": levels, "orders_failed": state.get("orders_failed") or {},
            "skipped": state.get("skipped") or []}


def _routes(sd: Path) -> dict[str, Any]:
    rows = _jsonl(sd / "routes.jsonl")[-ROUTE_RUNS:]
    sums = {k: sum(int(r.get(k) or 0) for r in rows)
            for k in ("direct_ok", "direct_fail", "fallback_ok", "fallback_fail")}
    return {"runs": len(rows), "failed_runs": sum(1 for r in rows if r.get("result") == "failed"), **sums,
            "last": rows[-1] if rows else None}


@router.get("/experimental/{env}/strategies")
async def experimental_strategies(request: Request, env: str) -> dict[str, Any]:
    sd = _data_dir(request) / "experimental_live" / _env(env)
    events = list(((_json(sd / "s4_events.json") or {}).get("events") or {}).values())
    runs = _jsonl(sd / "s4_runs.jsonl")
    ladder_at = (_json(sd / "ladder_report.json") or {}).get("generated_at")
    raw_scope = _json(_ROOT / SCOPE_PATH) or {}
    status = _json(sd / "status.json")
    scope_view = _scope()
    return _base(env=env, strategies=_strategies(raw_scope, env, sd), exits=_exits(sd),
                 ladder_generated_at=ladder_at,
                 liquidation_risk=_liquidation_risk(status, scope_view, sd),
                 rebalance_drift=_rebalance_drift(status, scope_view, sd),
                 s4={"events": sorted(events, key=lambda e: str(e.get("entry_day")), reverse=True),
                     "stopped": (sd / "STOP_S4").exists(), "last_run": runs[-1] if runs else None},
                 routes=_routes(sd))
