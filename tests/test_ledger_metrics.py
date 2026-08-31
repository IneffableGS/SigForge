"""C3 — EvaluationLedger read-only projection tests (no ledger semantics change)."""
from __future__ import annotations

from pathlib import Path

from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.observability.ledger_metrics import (
    execution_quality_stats,
    factor_panel_health,
    governance_ledger_counts,
    latest_validation_stats,
    ledger_kind_counts,
)


def test_kind_counts(tmp_path: Path) -> None:
    ledger = EvaluationLedger(tmp_path / "l.db")
    ledger.append(trace_id="t1", symbol="SOL/USDT", kind="paper_alpha", payload={"alpha_bps": 1.0})
    ledger.append(trace_id="t2", symbol="SOL/USDT", kind="paper_alpha", payload={"alpha_bps": 2.0})
    ledger.append(trace_id="t3", symbol="SOL/USDT", kind="live_alpha", payload={"alpha_bps": 3.0})
    counts = ledger_kind_counts(ledger, ("paper_alpha", "live_alpha"))
    assert counts == {"paper_alpha": 2, "live_alpha": 1}


def test_latest_validation_stats(tmp_path: Path) -> None:
    ledger = EvaluationLedger(tmp_path / "l.db")
    ledger.append(
        trace_id="a",
        symbol="SOL/USDT",
        kind="alpha_validation",
        payload={"ic": 0.03, "ic_ir": 0.8, "decay_halflife_days": 5},
    )
    ledger.append(
        trace_id="b",
        symbol="SOL/USDT",
        kind="alpha_validation",
        payload={"ic": 0.05, "ic_ir": 1.1, "decay_halflife_days": 3},
    )
    stats = latest_validation_stats(ledger)
    assert stats["ic"] == 0.05
    assert stats["ic_ir"] == 1.1
    assert stats["decay_halflife_days"] == 3


def test_latest_validation_stats_missing_fields(tmp_path: Path) -> None:
    ledger = EvaluationLedger(tmp_path / "l.db")
    ledger.append(trace_id="a", symbol="SOL/USDT", kind="alpha_validation", payload={"ic": 0.03})
    stats = latest_validation_stats(ledger)
    assert stats["ic"] == 0.03
    assert stats["ic_ir"] is None


def test_execution_quality_stats_empty(tmp_path: Path) -> None:
    ledger = EvaluationLedger(tmp_path / "l.db")
    stats = execution_quality_stats(ledger)
    assert stats["count"] == 0
    assert stats["mean_gap_bps"] is None


def test_governance_ledger_counts(tmp_path: Path) -> None:
    ledger = EvaluationLedger(tmp_path / "l.db")
    ledger.append(trace_id="a", symbol="SOL/USDT", kind="human_override", payload={})
    ledger.append(trace_id="b", symbol="SOL/USDT", kind="alpha_learning_trigger", payload={})
    counts = governance_ledger_counts(ledger)
    assert counts["human_override"] == 1
    assert counts["alpha_learning_trigger"] == 1
    assert counts["extends_prior"] == 0


def test_factor_panel_health_empty() -> None:
    class _EmptyPanel:
        def list_timestamps(self, *, exchange: str, limit: int = 100):
            return []

    health = factor_panel_health(_EmptyPanel())
    assert health == {"latest_timestamp": None, "has_panel": False}
