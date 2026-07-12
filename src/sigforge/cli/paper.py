from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.application.factory import _resolve_signal_bridge_path
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer5_execution.bridge.schema import EngineTarget, FillEngine
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer7_evolution.ledger import EvaluationLedger

_PAPER_PROFILE = "paper_alpha"


def _json_loads(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    return json.loads(raw)


def _parse_window(value: str) -> timedelta:
    text = value.strip().lower()
    if text.endswith("d"):
        return timedelta(days=int(text[:-1]))
    if text.endswith("h"):
        return timedelta(hours=int(text[:-1]))
    return timedelta(days=int(text))


def _iso_cutoff(window: str) -> str:
    return (datetime.now(timezone.utc) - _parse_window(window)).isoformat()


def _paths() -> tuple[Path, Path]:
    settings = load_sigforge_settings()
    data_dir = Path("data")
    bridge_path = _resolve_signal_bridge_path(settings, data_dir)
    ledger_path = data_dir / "sigforge_evaluation.db"
    return bridge_path, ledger_path


def _timeline_rows(
    bridge_path: Path,
    ledger_path: Path,
    *,
    trace_id: str | None,
    symbol: str | None,
    limit: int,
) -> list[dict[str, Any]]:
    SignalBridge(bridge_path)
    EvaluationLedger(ledger_path)
    rows: list[dict[str, Any]] = []

    with sqlite3.connect(bridge_path) as conn:
        conn.row_factory = sqlite3.Row
        clauses = ["engine_target = ?"]
        params: list[Any] = [EngineTarget.PAPER]
        if trace_id:
            clauses.append("trace_id = ?")
            params.append(trace_id)
        if symbol:
            clauses.append("symbol = ?")
            params.append(symbol)
        intents = conn.execute(
            f"""
            SELECT * FROM signal_intents
            WHERE {' AND '.join(clauses)}
            ORDER BY id DESC
            LIMIT ?
            """,
            [*params, limit],
        ).fetchall()
        for row in intents:
            rows.append(
                {
                    "event": "intent",
                    "timestamp": row["created_at"],
                    "trace_id": row["trace_id"],
                    "symbol": row["symbol"],
                    "intent_id": row["id"],
                    "status": row["status"],
                    "intent_type": row["intent_type"],
                    "side": row["side"],
                    "size_pct_equity": row["size_pct_equity"],
                    "confidence": row["confidence"],
                    "expected_edge_bps": row["expected_edge_bps"],
                    "regime": row["regime"],
                    "metadata": _json_loads(row["metadata"]),
                }
            )

        fill_clauses = ["f.engine = ?"]
        fill_params: list[Any] = [FillEngine.PAPER]
        if trace_id:
            fill_clauses.append("f.trace_id = ?")
            fill_params.append(trace_id)
        if symbol:
            fill_clauses.append("i.symbol = ?")
            fill_params.append(symbol)
        fills = conn.execute(
            f"""
            SELECT f.*, i.symbol, i.intent_type, i.side
            FROM fill_events f
            LEFT JOIN signal_intents i ON i.id = f.signal_intent_id
            WHERE {' AND '.join(fill_clauses)}
            ORDER BY f.id DESC
            LIMIT ?
            """,
            [*fill_params, limit],
        ).fetchall()
        for row in fills:
            rows.append(
                {
                    "event": "fill",
                    "timestamp": row["filled_at"],
                    "trace_id": row["trace_id"],
                    "symbol": row["symbol"],
                    "intent_id": row["signal_intent_id"],
                    "fill_id": row["id"],
                    "intent_type": row["intent_type"],
                    "side": row["side"],
                    "fill_price": row["fill_price"],
                    "amount": row["amount"],
                    "fee_usdt": row["fee_usdt"],
                    "slippage_bps": row["slippage_bps"],
                    "success": bool(row["success"]),
                    "ingested_at": row["ingested_at"],
                    "raw": _json_loads(row["raw"]),
                }
            )

    with sqlite3.connect(ledger_path) as conn:
        conn.row_factory = sqlite3.Row
        clauses = ["kind = ?"]
        params = [_PAPER_PROFILE]
        if trace_id:
            clauses.append("trace_id = ?")
            params.append(trace_id)
        if symbol:
            clauses.append("symbol = ?")
            params.append(symbol)
        ledger_rows = conn.execute(
            f"""
            SELECT * FROM evaluation_entries
            WHERE {' AND '.join(clauses)}
            ORDER BY id DESC
            LIMIT ?
            """,
            [*params, limit],
        ).fetchall()
        for row in ledger_rows:
            payload = _json_loads(row["payload"])
            rows.append(
                {
                    "event": _PAPER_PROFILE,
                    "timestamp": row["created_at"],
                    "trace_id": row["trace_id"],
                    "symbol": row["symbol"],
                    "ledger_id": row["id"],
                    "regime": row["regime"],
                    "pnl_usdt": payload.get("pnl_usdt"),
                    "alpha_bps": payload.get("alpha_bps"),
                    "payload": payload,
                }
            )

    rows.sort(key=lambda item: (str(item.get("timestamp") or ""), str(item.get("event") or "")), reverse=True)
    return rows[:limit]


def _pnl_summary(ledger_path: Path, *, symbol: str | None, window: str) -> dict[str, Any]:
    EvaluationLedger(ledger_path)
    cutoff = _iso_cutoff(window)
    with sqlite3.connect(ledger_path) as conn:
        conn.row_factory = sqlite3.Row
        clauses = ["kind = ?", "created_at >= ?"]
        params: list[Any] = [_PAPER_PROFILE, cutoff]
        if symbol:
            clauses.append("symbol = ?")
            params.append(symbol)
        rows = conn.execute(
            f"""
            SELECT trace_id, symbol, regime, payload, created_at
            FROM evaluation_entries
            WHERE {' AND '.join(clauses)}
            ORDER BY id
            """,
            params,
        ).fetchall()

    pnl_values: list[float] = []
    alpha_values: list[float] = []
    traces: list[str] = []
    for row in rows:
        payload = _json_loads(row["payload"])
        traces.append(row["trace_id"])
        if payload.get("pnl_usdt") is not None:
            pnl_values.append(float(payload["pnl_usdt"]))
        if payload.get("alpha_bps") is not None:
            alpha_values.append(float(payload["alpha_bps"]))

    wins = sum(1 for value in pnl_values if value > 0)
    losses = sum(1 for value in pnl_values if value < 0)
    trade_count = len(rows)
    total_pnl = sum(pnl_values)
    avg_alpha = sum(alpha_values) / len(alpha_values) if alpha_values else 0.0
    win_rate = wins / len(pnl_values) if pnl_values else 0.0

    return {
        "profile": _PAPER_PROFILE,
        "symbol": symbol,
        "window": window,
        "since": cutoff,
        "trade_count": trade_count,
        "pnl_count": len(pnl_values),
        "total_pnl_usdt": total_pnl,
        "avg_pnl_usdt": total_pnl / len(pnl_values) if pnl_values else 0.0,
        "avg_alpha_bps": avg_alpha,
        "win_rate": win_rate,
        "wins": wins,
        "losses": losses,
        "trace_ids": traces,
    }


def cmd_timeline(args: argparse.Namespace) -> int:
    bridge_path, ledger_path = _paths()
    rows = _timeline_rows(
        bridge_path,
        ledger_path,
        trace_id=args.trace_id,
        symbol=args.symbol,
        limit=args.limit,
    )
    payload = {
        "profile": _PAPER_PROFILE,
        "bridge_path": str(bridge_path),
        "ledger_path": str(ledger_path),
        "trace_id": args.trace_id,
        "symbol": args.symbol,
        "count": len(rows),
        "timeline": rows,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        if not rows:
            print("paper timeline: no rows")
            return 0
        for row in rows:
            detail = row.get("intent_type") or row.get("pnl_usdt") or row.get("fill_price")
            print(f"{row['timestamp']} {row['event']} trace={row['trace_id']} symbol={row.get('symbol')} detail={detail}")
    return 0


def cmd_pnl(args: argparse.Namespace) -> int:
    _bridge_path, ledger_path = _paths()
    payload = _pnl_summary(ledger_path, symbol=args.symbol, window=args.window)
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"paper pnl window={payload['window']} symbol={payload['symbol'] or '*'} "
            f"trades={payload['trade_count']} pnl_usdt={payload['total_pnl_usdt']:.4f} "
            f"avg_alpha_bps={payload['avg_alpha_bps']:.2f} win_rate={payload['win_rate']:.1%}"
        )
    return 0


def cmd_compare_live(args: argparse.Namespace) -> int:
    from sigforge.layer7_evolution.alpha.paper_live_gap import (
        build_paper_live_gap_report,
        render_paper_live_gap_json,
        render_paper_live_gap_text,
    )

    _bridge_path, ledger_path = _paths()
    if not ledger_path.exists():
        print("paper compare-live: ledger not found")
        return 1
    ledger = EvaluationLedger(ledger_path)
    report = build_paper_live_gap_report(
        ledger,
        window=args.window,
        symbol=args.symbol,
    )
    if args.json:
        print(render_paper_live_gap_json(report))
    else:
        print(render_paper_live_gap_text(report))
    return 0


def register_parsers(sub: argparse._SubParsersAction) -> None:
    paper = sub.add_parser("paper", help="Paper trading timeline and PnL")
    paper_sub = paper.add_subparsers(dest="paper_command", required=True)

    timeline = paper_sub.add_parser("timeline", help="Show paper SignalBridge + ledger timeline")
    timeline.add_argument("--trace-id", default=None)
    timeline.add_argument("--symbol", default=None)
    timeline.add_argument("--limit", type=int, default=50)
    timeline.add_argument("--json", action="store_true")

    pnl = paper_sub.add_parser("pnl", help="Aggregate paper_alpha PnL")
    pnl.add_argument("--symbol", default=None)
    pnl.add_argument("--window", default="30d")
    pnl.add_argument("--json", action="store_true")

    compare = paper_sub.add_parser("compare-live", help="Paper vs live alpha/gap comparison")
    compare.add_argument("--symbol", default=None)
    compare.add_argument("--window", default="30d")
    compare.add_argument("--json", action="store_true")


def dispatch(command: str, args: argparse.Namespace) -> int | None:
    if command != "paper":
        return None
    cmd = args.paper_command
    if cmd == "timeline":
        return cmd_timeline(args)
    if cmd == "pnl":
        return cmd_pnl(args)
    if cmd == "compare-live":
        return cmd_compare_live(args)
    return 1
