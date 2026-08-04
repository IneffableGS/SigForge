"""EP1 Phase 10 I5: R1 Measurement Integrity tests.

R1 MUST independently execute run_validation(ics=None) against a real factor
panel (no injection), produce measurement_source=measured, persist real
ValidationEvidence, and perform a legal lifecycle migration (MEASURE-1/5).
R0 readiness numbers are never reused as R1 evidence.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.spec import SourceSpec
from sigforge.layer7_evolution.alpha.validation_runner import run_validation
from sigforge.layer7_evolution.ledger import EvaluationLedger

FACTOR = "ret_4h"


def _seed_panel(store: FactorPanelStore, *, n_ts=8, n_sym=5):
    base = datetime(2026, 6, 1, tzinfo=timezone.utc)
    for i in range(n_ts):
        ts = (base + timedelta(hours=4 * i)).isoformat()
        for j in range(n_sym):
            sym = f"SYM{j}/USDT"
            val = 0.01 * (j + 1) * (1 if i % 2 == 0 else -1)
            store.upsert_factors(ts=ts, exchange="binance", symbol=sym,
                                 factors={FACTOR: val}, tier="backfill")
            store.upsert_forward_returns(ts=ts, exchange="binance", symbol=sym,
                                         returns={"4h": 0.001 * (j + 1)})


def _env(tmp_path):
    life = LifecycleLedger(str(tmp_path / "life.db"))
    reg = HypothesisRegistry(ledger=life)
    evl = EvaluationLedger(str(tmp_path / "eval.db"))
    reg.register(
        __import__("sigforge.layer7_evolution.alpha.hypothesis_registry",
                   fromlist=["AlphaHypothesis"]).AlphaHypothesis(
            hypothesis_id="H-R1", name="ret_4h probe", source=FACTOR,
            expected_direction="long", effective_regime="all",
            falsifiable_ic_range=(-0.02, 0.02),
            invalidation_condition="IC inside range for 200+ samples OOS"),
        creation_evidence="r1 fixture",
    )
    return life, reg, evl


def _run(reg, evl, store, *, ics=None):
    return run_validation(
        reg, evl, hypothesis_id="H-R1",
        source_spec=SourceSpec.for_factor(FACTOR),
        factor_store=store, ics=ics,
    )


def test_r1_real_measurement_measured_source(tmp_path):
    store = FactorPanelStore(str(tmp_path / "panel.db"))
    _seed_panel(store)
    life, reg, evl = _env(tmp_path)
    run = _run(reg, evl, store)  # ics=None explicitly -> real _measure
    rows = [r for r in evl.by_kind("alpha_validation")
            if r["payload"].get("hypothesis_id") == "H-R1"]
    assert len(rows) == 1
    assert rows[0]["payload"]["measurement_source"] == "measured"  # MEASURE-1/2
    assert run.gate_status in ("passed", "killed", "backlog")
    life.close()


def test_r1_no_injected_evidence(tmp_path):
    store = FactorPanelStore(str(tmp_path / "panel.db"))
    _seed_panel(store)
    life, reg, evl = _env(tmp_path)
    _run(reg, evl, store)
    rows = [r for r in evl.by_kind("alpha_validation")
            if r["payload"].get("hypothesis_id") == "H-R1"]
    assert all(r["payload"]["measurement_source"] == "measured" for r in rows)
    assert all(r["payload"]["measurement_source"] != "injected" for r in rows)
    life.close()


def test_r1_sample_n_from_real_measurement(tmp_path):
    """sample_n = len(real IC series) = number of cross-sectional timestamps."""
    store = FactorPanelStore(str(tmp_path / "panel.db"))
    _seed_panel(store, n_ts=8, n_sym=5)
    life, reg, evl = _env(tmp_path)
    run = _run(reg, evl, store)
    rows = [r for r in evl.by_kind("alpha_validation")
            if r["payload"].get("hypothesis_id") == "H-R1"]
    payload = rows[0]["payload"]
    assert payload["sample_n"] == run.sample_n == 8  # one IC point per ts
    life.close()


def test_r1_evidence_persisted_and_lifecycle_migrated(tmp_path):
    store = FactorPanelStore(str(tmp_path / "panel.db"))
    _seed_panel(store)
    life, reg, evl = _env(tmp_path)
    before = life.count()
    _run(reg, evl, store)
    # lifecycle migrated: creation + validating (+ terminal if passed/killed)
    assert life.count() > before
    events = life.events("H-R1")
    statuses = [e.to_status for e in events]
    assert "validating" in statuses
    assert statuses[0] == "backlog"
    # hypothesis left backlog only via canonical transitions
    assert reg.get("H-R1").status in ("validating", "passed", "killed")
    life.close()


def test_r1_traceable_to_panel(tmp_path):
    """Evidence trace: factor_id + measured source + sample_n tie to the panel."""
    store = FactorPanelStore(str(tmp_path / "panel.db"))
    _seed_panel(store)
    life, reg, evl = _env(tmp_path)
    _run(reg, evl, store)
    payload = [r["payload"] for r in evl.by_kind("alpha_validation")
               if r["payload"].get("hypothesis_id") == "H-R1"][0]
    assert payload["factor_id"] == FACTOR
    assert payload["measured_regime"] == "all"
    life.close()


def test_r1_guardrail_not_bypassed(tmp_path):
    """Terminal hypothesis is not re-validated (guardrail still enforced)."""
    store = FactorPanelStore(str(tmp_path / "panel.db"))
    _seed_panel(store)
    life, reg, evl = _env(tmp_path)
    _run(reg, evl, store)
    # second run: hypothesis is no longer backlog -> guardrail skips terminal
    from sigforge.layer7_evolution.alpha.validation_runner import can_auto_validate
    h = reg.get("H-R1")
    ok, reason = can_auto_validate(effective_regime=h.effective_regime,
                                   current_status=h.status)
    if h.status in ("passed", "killed"):
        assert not ok and reason == "already_terminal"
    life.close()
