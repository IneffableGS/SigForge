from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

from sigforge.core.config.settings import AlphaSettings, OpsGateSettings
from sigforge.layer7_evolution.alpha.decay import AlphaDecayMonitor
from sigforge.layer7_evolution.alpha.ops_gate import evaluate_ops_gate
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.persistence.signal_store import SignalStore


def _set_created_at(ledger: EvaluationLedger, trace_id: str, created_at: datetime) -> None:
    with sqlite3.connect(ledger.db_path) as conn:
        conn.execute(
            "UPDATE evaluation_entries SET created_at = ? WHERE trace_id = ?",
            (created_at.isoformat(), trace_id),
        )


def _append_live_alpha(
    ledger: EvaluationLedger,
    trace_id: str,
    *,
    excess_alpha_bps: float,
    created_at: datetime,
) -> None:
    ledger.append(
        trace_id=trace_id,
        symbol="BTC/USDT",
        kind="live_alpha",
        payload={
            "alpha_bps": 10.0,
            "excess_alpha_bps": excess_alpha_bps,
            # B3 sample-quality hard requirements (fill-loop closure markers)
            "fill_id": f"{trace_id}-fill",
            "oms_fill": True,
            "fee_usdt": 0.0,
            "mode": "testnet",
        },
        regime="trending",
    )
    _set_created_at(ledger, trace_id, created_at)


def _append_execution_gap(ledger: EvaluationLedger, trace_id: str, gap_bps: float) -> None:
    ledger.append(
        trace_id=trace_id,
        symbol="BTC/USDT",
        kind="execution_gap",
        payload={"gap_bps": gap_bps, "fill_price": 100.0, "expected_price": 100.0},
        regime="trending",
    )


def test_ops_gate_disabled_verdict(tmp_path):
    ledger = EvaluationLedger(tmp_path / "eval.db")
    settings = AlphaSettings(ops_gate=OpsGateSettings(enabled=False))

    result = evaluate_ops_gate(ledger, settings)

    assert result.verdict == "disabled"
    assert result.checks == []
    assert result.reason == "ops_gate disabled"


def test_ops_gate_insufficient_samples_no_go(tmp_path):
    ledger = EvaluationLedger(tmp_path / "eval.db")
    settings = AlphaSettings(
        min_live_samples=3,
        soak_days_target=1,
        ops_gate=OpsGateSettings(require_ft_health=False),
    )

    result = evaluate_ops_gate(ledger, settings, decay_ok=True)

    checks = {check.key: check for check in result.checks}
    assert result.verdict == "no_go"
    assert checks["samples"].status == "fail"
    assert checks["samples"].value == 0


def test_ops_gate_gap_over_threshold_no_go(tmp_path):
    ledger = EvaluationLedger(tmp_path / "eval.db")
    now = datetime.now(timezone.utc)
    for idx, days_ago in enumerate([2, 1, 0]):
        _append_live_alpha(
            ledger,
            f"live-{idx}",
            excess_alpha_bps=5.0,
            created_at=now - timedelta(days=days_ago),
        )
    _append_execution_gap(ledger, "gap-1", 20.0)

    settings = AlphaSettings(
        min_live_samples=3,
        soak_days_target=1,
        ops_gate=OpsGateSettings(gap_p50_max_bps=15.0, require_ft_health=False),
    )

    result = evaluate_ops_gate(ledger, settings, decay_ok=True)

    checks = {check.key: check for check in result.checks}
    assert result.verdict == "no_go"
    assert checks["gap_p50"].status == "fail"
    assert checks["gap_p50"].value == 20.0
    assert checks["gap_p50"].threshold == 15.0


def test_ops_gate_passing_synthetic_go(tmp_path):
    ledger = EvaluationLedger(tmp_path / "eval.db")
    now = datetime.now(timezone.utc)
    for idx, days_ago in enumerate([2, 1, 0]):
        _append_live_alpha(
            ledger,
            f"live-{idx}",
            excess_alpha_bps=6.0,
            created_at=now - timedelta(days=days_ago),
        )
    _append_execution_gap(ledger, "gap-1", 4.0)
    _append_execution_gap(ledger, "gap-2", -6.0)

    settings = AlphaSettings(
        min_live_samples=3,
        soak_days_target=1,
        ops_gate=OpsGateSettings(
            gap_p50_max_bps=15.0,
            excess_min_bps=0.0,
            require_ft_health=False,
        ),
    )

    result = evaluate_ops_gate(ledger, settings, decay_ok=True)

    checks = {check.key: check for check in result.checks}
    assert result.verdict == "go"
    assert checks["samples"].status == "pass"
    assert checks["soak"].status == "pass"
    assert checks["gap_p50"].status == "pass"
    assert checks["excess"].status == "pass"


def test_ops_gate_resolves_decay_from_monitor_without_manual_override(tmp_path):
    ledger = EvaluationLedger(tmp_path / "eval.db")
    now = datetime.now(timezone.utc)
    for idx, days_ago in enumerate([2, 1, 0]):
        _append_live_alpha(
            ledger,
            f"live-monitor-{idx}",
            excess_alpha_bps=6.0,
            created_at=now - timedelta(days=days_ago),
        )
    _append_execution_gap(ledger, "gap-monitor-1", 4.0)
    _append_execution_gap(ledger, "gap-monitor-2", -6.0)

    store = SignalStore(tmp_path / "signals.db")
    for idx in range(3):
        signal_id = store.record(
            trace_id=f"signal-monitor-{idx}",
            symbol="BTC/USDT",
            regime="trending",
            bias="long",
            confidence=0.7,
            price_at_signal=100.0,
            agent_votes={},
        )
        store.mark_outcome(
            signal_id,
            price_after=101.0,
            return_pct=0.01,
            correct=True,
        )
    monitor = AlphaDecayMonitor(store, window_days=30, min_samples=2, metric="hit_rate")
    settings = AlphaSettings(
        min_live_samples=3,
        soak_days_target=1,
        decay_halt_threshold=-0.05,
        ops_gate=OpsGateSettings(
            gap_p50_max_bps=15.0,
            excess_min_bps=0.0,
            require_ft_health=False,
        ),
    )

    result = evaluate_ops_gate(ledger, settings, decay_monitor=monitor)

    checks = {check.key: check for check in result.checks}
    assert result.verdict == "go"
    assert checks["decay"].status == "pass"
