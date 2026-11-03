"""H-HLPOS-24H evaluator: decision snapshots, signal, PIT entry/exit, gate."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sigforge.layer7_evolution.research.h_hlpos import (
    MIN_DECISIONS,
    build_trades,
    daily_decision_snapshots,
    evaluate,
    net_ratio,
)
from sigforge.layer7_evolution.research.validation import base_round_trip_cost_bps
from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade

FREEZE = datetime(2026, 10, 25, 16, 0, tzinfo=timezone.utc)


def _row(at: datetime, long: float, short: float) -> dict:
    return {"snapshot_at": at.isoformat(), "long_notional": long, "short_notional": short,
            "net_notional": long - short}


def test_net_ratio_and_decision_window() -> None:
    assert net_ratio({"long_notional": 0, "short_notional": 0, "net_notional": 0}) is None
    assert net_ratio(_row(FREEZE, 30, 10)) == 0.5
    d = datetime(2026, 10, 26, tzinfo=timezone.utc)
    rows = [_row(d + timedelta(minutes=38), 1, 1), _row(d + timedelta(minutes=50), 2, 1),
            _row(d + timedelta(hours=1, minutes=38), 3, 1)]
    picked = daily_decision_snapshots(rows)
    assert list(picked) == ["2026-10-26"] and picked["2026-10-26"]["snapshot_at"].endswith("00:38:00+00:00")


def test_trades_follow_the_change_and_use_bars_after_the_snapshot() -> None:
    d1 = datetime(2026, 10, 26, 0, 38, tzinfo=timezone.utc)
    d2 = d1 + timedelta(days=1)
    before = FREEZE - timedelta(days=1)  # pre-freeze decision is never used
    positioning = {"BTC": [_row(before, 1, 1), _row(d1, 10, 30), _row(d2, 20, 20)],
                   "ETH": [_row(d1, 20, 20), _row(d2, 10, 30)]}
    entry = d2.replace(minute=0) + timedelta(hours=1)  # first bar starting after the snapshot
    bars = {sym: [{"ts": entry.isoformat(), "close": 100.0},
                  {"ts": (entry + timedelta(hours=24)).isoformat(), "close": 102.0}]
            for sym in ("BTC/USDT", "ETH/USDT")}
    trades = {t.symbol: t for t in build_trades(positioning, bars, freeze_at=FREEZE)}
    assert trades["BTC/USDT"].direction == 1 and trades["ETH/USDT"].direction == -1
    assert abs(trades["BTC/USDT"].gross_bps - 200.0) < 1e-9
    assert abs(trades["BTC/USDT"].net_bps - (200.0 - base_round_trip_cost_bps())) < 1e-9
    assert len(trades) == 2  # d1 has no previous-day snapshot


def test_gate_waits_for_the_preregistered_sample() -> None:
    def trade(i: int, net: float) -> PanelTrade:
        return PanelTrade(symbol="BTC/USDT", timestamp=i * 86400, direction=1, regime="all",
                          gross_bps=net + 18.1, net_bps=net, mae_bps=None)

    assert evaluate([trade(i, 50.0) for i in range(MIN_DECISIONS - 1)])["verdict"] == "EVIDENCE MISSING"
    strong = evaluate([trade(i, 60.0 + (i % 3)) for i in range(MIN_DECISIONS)])
    assert strong["verdict"] == "PASS" and strong["ci_low_bps"] >= 22.0
    weak = evaluate([trade(i, (-1) ** i * 40.0) for i in range(MIN_DECISIONS)])
    assert weak["verdict"] == "FAIL"


def test_frozen_files_match_the_preregistration_lock() -> None:
    import hashlib
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    lock = json.loads((root / "docs/audits/2026-10-25-h-hlpos-24h-preregistration-lock.json").read_text(encoding="utf-8"))
    for rel, digest in lock["files"].items():
        data = (root / rel).read_bytes().replace(b"\r\n", b"\n")
        assert hashlib.sha256(data).hexdigest() == digest, f"{rel} changed after the H-HLPOS-24H freeze"
