"""Item 2b: cutoff-filtered factor validation fails closed below 200 samples.

Zero writes on insufficiency (no alpha_validation, no lifecycle transition);
default (since_iso=None) and injected-evidence paths stay unchanged.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sigforge.layer7_evolution.alpha.hypothesis_registry import (
    AlphaHypothesis,
    HypothesisRegistry,
)
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.spec import SourceSpec
from sigforge.layer7_evolution.alpha.validation_runner import run_validation
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.layer2_factor.store import FactorPanelStore


def _ts(hours: int) -> str:
    return (datetime(2026, 8, 11, tzinfo=timezone.utc) + timedelta(hours=hours)).isoformat()


def _seed_panel(store: FactorPanelStore, n_ts: int) -> list[str]:
    symbols = ["A/USDT", "B/USDT", "C/USDT"]
    ts_list = [_ts(4 + i * 4) for i in range(n_ts)]  # all strictly after H07 cutoff
    for i, ts in enumerate(ts_list):
        for idx, sym in enumerate(symbols):
            store.upsert_factors(
                ts=ts, exchange="binance", symbol=sym,
                factors={"probe": float(i) + idx * 10.0},
            )
            store.upsert_forward_returns(
                ts=ts, exchange="binance", symbol=sym,
                returns={"4h": 0.01 * (idx + 1) * (0.5 + (i % 2))},
            )
    return ts_list


def _registry(tmp_path) -> tuple[HypothesisRegistry, LifecycleLedger]:
    ledger = LifecycleLedger(tmp_path / "lifecycle.db")
    registry = HypothesisRegistry(
        hypotheses=[
            AlphaHypothesis(
                hypothesis_id="H07T",
                name="t",
                source="probe",
                source_type="factor",
                symbol="BTC/USDT",
                expected_direction="long",
                effective_regime="all",
                falsifiable_ic_range=(-0.02, 0.02),
                invalidation_condition="ic for 200+ oos",
                status="backlog",
            )
        ],
        ledger=ledger,
    )
    return registry, ledger


CUTOFF = "2026-08-11T02:07:06.515639+00:00"


def test_insufficient_oos_samples_skips_zero_writes(tmp_path) -> None:
    registry, ledger = _registry(tmp_path)
    store = FactorPanelStore(tmp_path / "panel.db")
    _seed_panel(store, n_ts=5)  # 5 < 200 post-cutoff samples
    evaluation = EvaluationLedger(tmp_path / "eval.db")
    run = run_validation(
        registry,
        evaluation,
        hypothesis_id="H07T",
        source_spec=SourceSpec.for_factor("probe"),
        factor_store=store,
        exchange="binance",
        since_iso=CUTOFF,
    )
    assert run.gate_status == "skipped"
    assert run.skipped_reason.startswith("insufficient_oos_samples")
    assert run.sample_n == 0
    assert evaluation.by_kind("alpha_validation") == []
    assert registry.get("H07T").status == "backlog"  # no lifecycle transition
    ledger.close()


def test_default_path_unchanged(tmp_path) -> None:
    registry, ledger = _registry(tmp_path)
    store = FactorPanelStore(tmp_path / "panel.db")
    _seed_panel(store, n_ts=5)
    evaluation = EvaluationLedger(tmp_path / "eval.db")
    run = run_validation(
        registry,
        evaluation,
        hypothesis_id="H07T",
        source_spec=SourceSpec.for_factor("probe"),
        factor_store=store,
        exchange="binance",
    )
    assert run.skipped_reason == ""
    assert run.measured == 5
    assert evaluation.by_kind("alpha_validation") != []  # normal path writes
    assert registry.get("H07T").status == "validating"
    ledger.close()


def test_guard_passes_when_samples_meet_floor(tmp_path) -> None:
    registry, ledger = _registry(tmp_path)
    store = FactorPanelStore(tmp_path / "panel.db")
    _seed_panel(store, n_ts=5)
    evaluation = EvaluationLedger(tmp_path / "eval.db")
    run = run_validation(
        registry,
        evaluation,
        hypothesis_id="H07T",
        source_spec=SourceSpec.for_factor("probe"),
        factor_store=store,
        exchange="binance",
        since_iso=CUTOFF,
        min_oos_samples=3,  # 5 >= 3 -> guard passes; gate still backlogs (n<200)
    )
    assert run.skipped_reason == ""
    assert run.gate_status == "backlog"
    assert evaluation.by_kind("alpha_validation") != []
    ledger.close()


def test_injected_evidence_path_ignores_guard(tmp_path) -> None:
    registry, ledger = _registry(tmp_path)
    evaluation = EvaluationLedger(tmp_path / "eval.db")
    ics = [0.01] * 50
    returns = [0.0] * 50
    run = run_validation(
        registry,
        evaluation,
        hypothesis_id="H07T",
        source_spec=SourceSpec.for_factor("probe"),
        factor_store=None,
        exchange="binance",
        since_iso=CUTOFF,
        ics=ics,
        window_returns=returns,
    )
    assert run.skipped_reason == ""
    assert run.measured == 50
    ledger.close()


def test_subfloor_filtered_run_writes_no_factor_ic(tmp_path) -> None:
    """run_validation with since_iso + <min_oos_samples: no factor_ic row either."""
    registry, ledger = _registry(tmp_path)
    store = FactorPanelStore(tmp_path / "panel.db")
    _seed_panel(store, n_ts=5)  # 5 < 200 post-cutoff samples
    evaluation = EvaluationLedger(tmp_path / "eval.db")
    run = run_validation(
        registry,
        evaluation,
        hypothesis_id="H07T",
        source_spec=SourceSpec.for_factor("probe"),
        factor_store=store,
        exchange="binance",
        since_iso=CUTOFF,
    )
    assert run.gate_status == "skipped"
    assert run.skipped_reason.startswith("insufficient_oos_samples")
    assert store.latest_ic(factor_id="probe") == []  # no factor_ic write
    assert evaluation.by_kind("alpha_validation") == []
    assert registry.get("H07T").status == "backlog"
    ledger.close()


def test_full_window_filtered_run_writes_factor_ic(tmp_path) -> None:
    """since_iso + samples >= floor: legitimate measurement persists factor_ic."""
    registry, ledger = _registry(tmp_path)
    store = FactorPanelStore(tmp_path / "panel.db")
    _seed_panel(store, n_ts=5)
    evaluation = EvaluationLedger(tmp_path / "eval.db")
    run = run_validation(
        registry,
        evaluation,
        hypothesis_id="H07T",
        source_spec=SourceSpec.for_factor("probe"),
        factor_store=store,
        exchange="binance",
        since_iso=CUTOFF,
        min_oos_samples=3,  # 5 >= 3 -> guard passes
    )
    assert run.skipped_reason == ""
    rows = store.latest_ic(factor_id="probe", horizon="4h")
    assert len(rows) == 1
    assert rows[0]["sample_n"] == 5
    ledger.close()
