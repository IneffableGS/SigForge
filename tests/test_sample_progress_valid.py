"""Task B4: sample_progress uses valid count; ops_gate emits ratio warning (TDD-first)."""

from __future__ import annotations

import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Minimal stubs so this file can be imported by CI (full pytest with pydantic)
# as well as the local Python-3.12 direct-import runner.
# ---------------------------------------------------------------------------
from sigforge.layer7_evolution.alpha.sample_progress import (
    LiveSampleProgress,
    build_live_sample_progress,
)
from sigforge.layer7_evolution.alpha.ops_gate import (
    OpsCheck,
    OpsGateResult,
    evaluate_ops_gate,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_ledger(tmp_path: Path) -> EvaluationLedger:
    return EvaluationLedger(tmp_path / "eval.db")


def _insert_row(
    ledger: EvaluationLedger,
    *,
    fill_id: str,
    mode: str = "testnet",
    oms_fill: bool = True,
    fee_usdt: float = 0.0,
    created_at: str | None = None,
    excess_alpha_bps: float | None = None,
) -> None:
    """Insert a live_alpha row directly into the ledger DB."""
    import json
    payload = {
        "fill_id": fill_id,
        "oms_fill": oms_fill,
        "fee_usdt": fee_usdt,
        "mode": mode,
        "outcome_id": f"outcome-{fill_id}",
        "success": True,
    }
    if excess_alpha_bps is not None:
        payload["excess_alpha_bps"] = excess_alpha_bps
    ts = created_at or datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(ledger.db_path) as conn:
        conn.execute(
            "INSERT INTO evaluation_entries (trace_id, symbol, kind, regime, payload, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (fill_id, "BTC/USDT", "live_alpha", "", json.dumps(payload), ts),
        )


def _insert_gap_row(
    ledger: EvaluationLedger,
    *,
    fill_id: str,
    gap_bps: float,
    created_at: str | None = None,
) -> None:
    """Insert an execution_gap row so gap_p50 resolves to pass."""
    import json
    payload = {
        "gap_bps": gap_bps,
        "fill_price": 100.0,
        "expected_price": 100.0,
    }
    ts = created_at or datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(ledger.db_path) as conn:
        conn.execute(
            "INSERT INTO evaluation_entries (trace_id, symbol, kind, regime, payload, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (fill_id, "BTC/USDT", "execution_gap", "", json.dumps(payload), ts),
        )


def _alpha_settings(min_samples: int = 10, soak_days: int = 1):
    """Return a minimal AlphaSettings-like object."""
    from sigforge.core.config.settings import AlphaSettings
    s = AlphaSettings()
    s.min_live_samples = min_samples
    s.soak_days_target = soak_days
    return s


# ---------------------------------------------------------------------------
# sample_progress: valid count
# ---------------------------------------------------------------------------

def test_progress_counts_only_valid_rows(tmp_path):
    """live_count must equal valid rows, not total rows."""
    ledger = _make_ledger(tmp_path)
    settings = _alpha_settings(min_samples=5)

    # 3 valid, 2 invalid (missing oms_fill)
    for i in range(3):
        _insert_row(ledger, fill_id=f"ord-{i}")
    for i in range(3, 5):
        _insert_row(ledger, fill_id=f"bad-{i}", oms_fill=False)

    progress = build_live_sample_progress(ledger, settings)

    assert progress.live_count == 3, f"expected 3 valid, got {progress.live_count}"
    assert progress.total_count == 5, f"expected 5 total, got {progress.total_count}"


def test_progress_gate_ready_uses_valid_count(tmp_path):
    """gate_ready must be based on valid count, not total."""
    ledger = _make_ledger(tmp_path)
    settings = _alpha_settings(min_samples=3, soak_days=0)

    # 3 valid
    _insert_row(ledger, fill_id="v1")
    _insert_row(ledger, fill_id="v2")
    _insert_row(ledger, fill_id="v3")
    # 2 invalid
    _insert_row(ledger, fill_id="bad1", oms_fill=False)
    _insert_row(ledger, fill_id="bad2", mode="paper")

    progress = build_live_sample_progress(ledger, settings)

    assert progress.live_count == 3
    assert progress.gate_ready is True


def test_progress_gate_not_ready_when_valid_below_min(tmp_path):
    """gate_ready=False when valid < min_samples even if total >= min_samples."""
    ledger = _make_ledger(tmp_path)
    settings = _alpha_settings(min_samples=5, soak_days=0)

    # 3 valid + 3 invalid = 6 total, but only 3 valid < 5
    for i in range(3):
        _insert_row(ledger, fill_id=f"v{i}")
    for i in range(3):
        _insert_row(ledger, fill_id=f"b{i}", oms_fill=False)

    progress = build_live_sample_progress(ledger, settings)

    assert progress.live_count == 3
    assert progress.gate_ready is False


def test_progress_valid_ratio_field_present(tmp_path):
    """LiveSampleProgress must expose valid_ratio."""
    ledger = _make_ledger(tmp_path)
    settings = _alpha_settings()
    _insert_row(ledger, fill_id="v1")
    _insert_row(ledger, fill_id="bad1", oms_fill=False)

    progress = build_live_sample_progress(ledger, settings)

    assert hasattr(progress, "valid_ratio"), "LiveSampleProgress missing valid_ratio field"
    assert abs(progress.valid_ratio - 0.5) < 1e-6, f"expected 0.5, got {progress.valid_ratio}"


# ---------------------------------------------------------------------------
# ops_gate: valid_ratio warning check
# ---------------------------------------------------------------------------

def test_ops_gate_ratio_warning_check_present_when_low(tmp_path):
    """ops_gate result must include a 'valid_ratio' warning check when ratio < 0.95."""
    ledger = _make_ledger(tmp_path)
    settings = _alpha_settings(min_samples=2, soak_days=0)

    # 1 valid, 1 invalid => ratio=0.5 < 0.95
    _insert_row(ledger, fill_id="v1")
    _insert_row(ledger, fill_id="bad1", oms_fill=False)

    result = evaluate_ops_gate(ledger, settings)

    ratio_checks = [c for c in result.checks if "ratio" in c.key.lower() or "valid_ratio" in c.key.lower()]
    assert ratio_checks, "No valid_ratio check found in ops_gate result"
    assert ratio_checks[0].status == "warning", (
        f"expected status='warning', got '{ratio_checks[0].status}'"
    )


def test_ops_gate_ratio_warning_does_not_cause_no_go(tmp_path):
    """valid_ratio warning must NOT make ops_gate verdict no_go on its own."""
    ledger = _make_ledger(tmp_path)
    # min_samples=1, soak=0 => passes other hard checks with 1 valid row
    settings = _alpha_settings(min_samples=1, soak_days=0)

    # 9 valid, 1 invalid => ratio=0.9 < 0.95, but valid >= min_samples
    for i in range(9):
        _insert_row(ledger, fill_id=f"v{i}", excess_alpha_bps=4.0)
    _insert_row(ledger, fill_id="bad1", oms_fill=False)
    # Include execution_gap rows so gap_p50 resolves to pass (not inconclusive)
    _insert_gap_row(ledger, fill_id="g1", gap_bps=2.0)
    _insert_gap_row(ledger, fill_id="g2", gap_bps=-1.0)

    # require_ft_health=False + decay_ok=True so the only non-pass is the ratio warning
    settings.ops_gate.require_ft_health = False
    result = evaluate_ops_gate(ledger, settings, decay_ok=True)

    # Warning check present
    ratio_checks = [c for c in result.checks if "ratio" in c.key.lower() or "valid_ratio" in c.key.lower()]
    assert ratio_checks, "No valid_ratio check in result"
    assert ratio_checks[0].status == "warning"

    # Verdict must NOT be no_go solely because of ratio
    assert result.verdict != "no_go", (
        f"verdict should not be no_go from ratio warning alone, got '{result.verdict}'"
    )


def test_ops_gate_no_ratio_warning_when_above_threshold(tmp_path):
    """No valid_ratio warning when ratio >= 0.95."""
    ledger = _make_ledger(tmp_path)
    settings = _alpha_settings(min_samples=1, soak_days=0)

    # 10 valid, 0 invalid => ratio=1.0
    for i in range(10):
        _insert_row(ledger, fill_id=f"v{i}")

    result = evaluate_ops_gate(ledger, settings)

    ratio_checks = [c for c in result.checks if "ratio" in c.key.lower() or "valid_ratio" in c.key.lower()]
    # Either no ratio check or status != "warning"
    for chk in ratio_checks:
        assert chk.status != "warning", (
            f"Unexpected ratio warning when ratio=1.0: {chk}"
        )
