"""Sprint 3B Commit 1: first-order live evidence aggregation (read-only)."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer7_evolution.alpha.first_order_evidence import (
    build_first_order_evidence,
)


def _seed_bridge(db_path: Path, *, engines=("native", "freqtrade")) -> None:
    SignalBridge(db_path)
    with sqlite3.connect(db_path) as con:
        for i, engine in enumerate(engines):
            con.execute(
                "INSERT INTO fill_events"
                " (signal_intent_id, trace_id, engine, fill_price, amount, fee_usdt,"
                " slippage_bps, success, raw, filled_at)"
                " VALUES (?, ?, ?, ?, 1.0, 0.0, ?, 1, '{}', ?)",
                (i + 1, f"t{i + 1}", engine, 100.0, 2.0 + i, f"2026-08-09T00:0{i + 1}:00Z"),
            )
        con.commit()


class _Ledger:
    def __init__(self, records=None):
        self._records = records or []

    def by_kind(self, kind):
        return [r for r in self._records if r["kind"] == kind]


def _live_record(trace, pnl_pct, regime="trending", created="2026-08-09T00:00:00Z"):
    return {
        "trace_id": trace,
        "kind": "live_alpha",
        "created_at": created,
        "payload": {"pnl_pct": pnl_pct, "regime": regime},
    }


def test_empty_state_is_honest(tmp_path) -> None:
    evidence = build_first_order_evidence(_Ledger(), bridge_path=tmp_path / "missing.db")
    assert evidence.status == "NO_LIVE_FILLS_YET"
    assert evidence.fills == 0
    assert evidence.tca is None
    assert evidence.pnl is None
    assert evidence.provenance == "real_fill_data"
    payload = evidence.to_dict()
    assert payload["status"] == "NO_LIVE_FILLS_YET"


def test_real_fills_aggregate_bridge_and_ledger(tmp_path) -> None:
    bridge = tmp_path / "bridge.db"
    _seed_bridge(bridge, engines=("native", "freqtrade"))
    ledger = _Ledger(
        [
            _live_record("t1", 0.01, regime="trending"),
            _live_record("t2", -0.005, regime="ranging", created="2026-08-09T00:00:01Z"),
        ]
    )
    evidence = build_first_order_evidence(ledger, bridge_path=bridge)
    assert evidence.status == "HAS_REAL_FILLS"
    assert evidence.fills == 2
    assert set(evidence.engines) == {"native", "freqtrade"}
    assert evidence.tca is not None
    assert evidence.tca["p50_slippage_bps"] == 2.0
    assert evidence.tca["sample_count"] == 2
    assert evidence.pnl is not None
    assert evidence.pnl["latest_pnl_pct"] == -0.005
    assert evidence.regimes == {"trending": 1, "ranging": 1}


def test_paper_only_is_not_real_evidence(tmp_path) -> None:
    bridge = tmp_path / "bridge.db"
    _seed_bridge(bridge, engines=("paper",))
    ledger = _Ledger([{"trace_id": "p1", "kind": "paper_alpha", "created_at": "x", "payload": {"pnl_pct": 0.01}}])
    evidence = build_first_order_evidence(ledger, bridge_path=bridge)
    assert evidence.status == "NO_LIVE_FILLS_YET"
    assert evidence.fills == 0
    assert evidence.paper_fills == 1


def _admin_parser():
    import argparse

    from sigforge.cli import admin as admin_mod

    parser = argparse.ArgumentParser(prog="sig-forge")
    sub = parser.add_subparsers(dest="command", required=True)
    admin_group = sub.add_parser("admin")
    admin_sub = admin_group.add_subparsers(dest="admin_cmd")
    admin_mod.register_admin_parsers(admin_sub)
    return parser


def test_cli_parser_and_empty_run(tmp_path) -> None:
    from sigforge.cli import admin as admin_mod

    ns = _admin_parser().parse_args(["admin", "first-order-evidence"])
    assert ns.config_dir == "config/soak_demo"
    assert ns.data_dir == "data/soak_testnet_v2"

    rc = asyncio.run(
        admin_mod.cmd_first_order_evidence(
            SimpleNamespace(
                config_dir=str(Path(__file__).resolve().parents[1] / "config"),
                data_dir=str(tmp_path / "profile"),
                json=True,
            )
        )
    )
    assert rc == 0
