# B4-I3: advance_cycle orchestration (ADR-0504 BC-2 / BC-3 / BC-5 / BC-6).

"""Tests lock the cycle advance decision:
- strict-order hard gate (format / n == cursor+1) rejects BEFORE any write;
- cycle_start = previous ADVANCED boundary (persisted, BC-5);
- A is the only blocking assertion (B-E3): A ok -> ADVANCED (boundary derived),
  A fail -> BLOCKED (cursor never moves);
- B/C/D failures are warn-only (recorded in assertions);
- dry-run computes the full decision with zero appends (no alpha_cycle.db file);
- BLOCKED reruns are unlimited; each rerun leaves an append-only trace.
"""
from __future__ import annotations

import json
from pathlib import Path

from sigforge.layer7_evolution.alpha.cycle import advance_cycle
from sigforge.layer7_evolution.alpha.cycle_ledger import (
    CYCLE_STATUS_ADVANCED,
    CYCLE_STATUS_BLOCKED,
    CycleLedger,
)
from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, approve_draft
from sigforge.layer7_evolution.alpha.hypothesis_registry import (
    AlphaHypothesis,
    HypothesisRegistry,
    restore_from_ledger,
)
from sigforge.layer7_evolution.alpha.lifecycle import (
    HypothesisTransitionEvent,
    LifecycleLedger,
    TransitionReason,
)
from sigforge.layer7_evolution.alpha.memory import (
    ValidationEvidence,
    record_validation_evidence,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger

BOUNDARY = "2026-08-02T09:30:00+00:00"  # latest cycle-1 terminal (H05 kill)


def _ev(
    hypothesis_id: str,
    from_status: str,
    to_status: str,
    primary: str,
    evidence: str = "",
    timestamp: str = "2026-08-02T08:00:00+00:00",
) -> HypothesisTransitionEvent:
    return HypothesisTransitionEvent(
        hypothesis_id=hypothesis_id,
        from_status=from_status,
        to_status=to_status,
        reason=TransitionReason(primary=primary, evidence=evidence),
        timestamp=timestamp,
    )


def _evidence(
    hypothesis_id: str,
    *,
    ic_mean: float,
    verdict_status: str,
    judgment: str | None,
    timestamp: str = "2026-08-02T10:00:00+00:00",
) -> ValidationEvidence:
    return ValidationEvidence(
        hypothesis_id=hypothesis_id,
        ic_mean=ic_mean,
        ic_ir=0.5,
        sample_n=210,
        verdict_status=verdict_status,
        judgment=judgment,
        ic_method="cross_sectional_pearson",
        factor_id="probe",
        normalized_ic_mean=ic_mean,
        normalized_ic_ir=0.5,
        falsifiable_ic_range=(-0.02, 0.02),
        timestamp=timestamp,
    )


def _draft(**overrides) -> DraftHypothesis:
    values = {
        "draft_id": "DR-TEST",
        "source": "ob_imbalance",
        "expected_direction": "long",
        "effective_regime": "all",
        "falsifiable_ic_range": (-0.02, 0.02),
        "invalidation_condition": "IC consistently negative for 200+ samples in OOS",
        "description": "cycle-2 draft",
        "name": "cycle-2 draft",
        "rationale": "responds to cycle-1 memory",
        "author_of_record": "analyst-1",
        "symbol": "BTC/USDT",
        "provenance": (),
        "extends_prior": None,
        "human_override": None,
    }
    values.update(overrides)
    return DraftHypothesis(**values)


def _seed_cycle1(tmp_path: Path) -> tuple[HypothesisRegistry, LifecycleLedger, EvaluationLedger]:
    """Deterministic cycle-1: H01 passed, H02/H05 killed, H03/H04 scaffolding."""
    lifecycle = LifecycleLedger(tmp_path / "alpha_lifecycle.db")
    # H01 passed (ma_crossover), terminal 09:00
    lifecycle.append(_ev("H01", "", "backlog", "", "initial registration", "2026-08-02T07:00:00+00:00"))
    lifecycle.append(_ev("H01", "backlog", "validating", "SAMPLE_INSUFFICIENT",
                         "n=50 < 200", "2026-08-02T08:00:00+00:00"))
    lifecycle.append(_ev("H01", "validating", "passed", "GATE_PASSED",
                         "gate verdict=passed", "2026-08-02T09:00:00+00:00"))
    # H02 killed (ob_imbalance), terminal 09:10
    lifecycle.append(_ev("H02", "", "backlog", "", "initial registration", "2026-08-02T07:00:00+00:00"))
    lifecycle.append(_ev("H02", "backlog", "validating", "SAMPLE_INSUFFICIENT",
                         "n=100 < 200", "2026-08-02T08:00:00+00:00"))
    lifecycle.append(_ev("H02", "validating", "killed", "IC_BELOW_RANGE",
                         "gate verdict=killed", "2026-08-02T09:10:00+00:00"))
    # H05 killed (news_sentiment), terminal 09:30 = boundary
    lifecycle.append(_ev("H05", "", "backlog", "", "initial registration", "2026-08-02T07:00:00+00:00"))
    lifecycle.append(_ev("H05", "backlog", "killed", "REGIME_MISMATCH",
                         "wrong direction in event_risk", "2026-08-02T09:30:00+00:00"))
    # H03/H04 scaffolding (creation only)
    lifecycle.append(_ev("H03", "", "backlog", "", "initial registration", "2026-08-02T07:00:00+00:00"))
    lifecycle.append(_ev("H04", "", "backlog", "", "initial registration", "2026-08-02T07:00:00+00:00"))

    registry = HypothesisRegistry(ledger=lifecycle)
    evaluation = EvaluationLedger(tmp_path / "sigforge_evaluation.db")
    record_validation_evidence(evaluation, _evidence("H01", ic_mean=0.18,
                                                     verdict_status="passed", judgment="validated"),
                               trace_id="c1-h01")
    record_validation_evidence(evaluation, _evidence("H02", ic_mean=0.006,
                                                     verdict_status="killed", judgment="falsified"),
                               trace_id="c1-h02")
    record_validation_evidence(evaluation, _evidence("H05", ic_mean=0.05,
                                                     verdict_status="killed", judgment="falsified"),
                               trace_id="c1-h05")
    record_validation_evidence(evaluation, _evidence("H03", ic_mean=0.01, verdict_status="backlog",
                                                     judgment="insufficient_evidence"),
                               trace_id="c1-h03")
    record_validation_evidence(evaluation, _evidence("H04", ic_mean=-0.005, verdict_status="backlog",
                                                     judgment="insufficient_evidence"),
                               trace_id="c1-h04")
    return registry, lifecycle, evaluation


def _legacy_repeat_evidence() -> str:
    """V1 contract without any lineage (simulated legacy import: machine
    pre-screen bypassed, B4 advance gate is the backstop)."""
    return json.dumps(
        {
            "event": "draft_approved",
            "author_of_record": "legacy-import",
            "symbol": "BTC/USDT",
            "rationale": "",
            "provenance": [],
            "extends_prior": None,
            "human_override": None,
            "lineage": None,
            "context": None,
            "reason_primary": "",
            "contract": {
                "source": "ob_imbalance",
                "expected_direction": "long",
                "effective_regime": "all",
                "falsifiable_ic_range": [-0.01, 0.01],
                "invalidation_condition": "IC below 0.01 for 200+ samples",
                "name": "ob imbalance repeat",
                "description": "legacy import, no lineage",
            },
        },
        ensure_ascii=False,
        sort_keys=True,
    )


def _register_repeat(registry: HypothesisRegistry) -> None:
    """Inject an unexplained (source, regime) repeat into cycle 2."""
    registry.register(
        AlphaHypothesis(
            hypothesis_id="H08",
            name="ob imbalance repeat",
            source="ob_imbalance",
            expected_direction="long",
            effective_regime="all",
            falsifiable_ic_range=(-0.01, 0.01),
            invalidation_condition="IC below 0.01 for 200+ samples",
            status="backlog",
            description="legacy import, no lineage",
        ),
        creation_evidence=_legacy_repeat_evidence(),
    )


def _add_cycle2_content(registry, evaluation) -> None:
    """B3C-2 hypotheses: H06 justified (extends H02), H07 new source (refs H01)."""
    approve_draft(
        _draft(draft_id="DR-C2-1", source="ob_imbalance", extends_prior="H02",
               provenance=("H02",), description="ob imbalance with volatility filter"),
        registry,
        author_of_record="analyst-1",
    )
    approve_draft(
        _draft(draft_id="DR-C2-2", source="funding_zscore", provenance=("H01",),
               description="funding zscore with regime filter"),
        registry,
        author_of_record="analyst-1",
    )
    for hyp_id in ("H06", "H07"):
        registry.update_status(hyp_id, "validating", reason_primary="SAMPLE_INSUFFICIENT",
                               evidence="n=120 < 200")
        registry.update_status(hyp_id, "passed", reason_primary="GATE_PASSED",
                               evidence="gate verdict=passed")
        record_validation_evidence(
            evaluation,
            _evidence(hyp_id, ic_mean=0.11, verdict_status="passed", judgment="validated",
                      timestamp="2026-08-03T00:00:00+00:00"),
            trace_id=f"c2-{hyp_id}",
        )


def _advance(registry, ledger, cycle_ledger, evaluation, cycle_id, dry_run=False):
    return advance_cycle(
        registry,
        cycle_ledger=cycle_ledger,
        evaluation=evaluation,
        lifecycle_ledger=ledger,
        cycle_id=cycle_id,
        dry_run=dry_run,
    )


class TestFirstAdvance:
    def test_empty_registry_b3c1_advances(self, tmp_path):
        lifecycle = LifecycleLedger(tmp_path / "life.db")
        registry = HypothesisRegistry(ledger=lifecycle)
        cl = CycleLedger(tmp_path / "alpha_cycle.db")
        try:
            out = _advance(registry, lifecycle, cl, None, "B3C-1")
            assert out.status == CYCLE_STATUS_ADVANCED
            assert out.appended
            assert out.cursor_before is None
            assert out.cursor_after == "B3C-1"
            assert out.cycle_start is None  # no previous ADVANCED -> single-cycle
            assert cl.cursor() == "B3C-1"
        finally:
            lifecycle.close()

    def test_boundary_derived_from_cycle1(self, tmp_path):
        registry, lifecycle, evaluation = _seed_cycle1(tmp_path)
        cl = CycleLedger(tmp_path / "alpha_cycle.db")
        try:
            out = _advance(registry, lifecycle, cl, evaluation, "B3C-1")
            assert out.status == CYCLE_STATUS_ADVANCED
            assert out.cycle_start is None
            event = cl.latest_by_status(CYCLE_STATUS_ADVANCED)
            assert event is not None
            assert event.boundary == BOUNDARY  # latest cycle-1 terminal (H05 kill)
        finally:
            lifecycle.close()


class TestMonotonicHardGate:
    def test_first_cycle_must_be_b3c1(self, tmp_path):
        lifecycle = LifecycleLedger(tmp_path / "life.db")
        registry = HypothesisRegistry(ledger=lifecycle)
        db = tmp_path / "alpha_cycle.db"
        cl = CycleLedger(db)
        try:
            out = _advance(registry, lifecycle, cl, None, "B3C-2")
            assert out.status == "REJECTED"
            assert not out.appended
            assert out.cursor_after is None
            assert not db.exists()  # zero side effects before any write
        finally:
            lifecycle.close()

    def test_strict_order_after_cursor(self, tmp_path):
        registry, lifecycle, evaluation = _seed_cycle1(tmp_path)
        cl = CycleLedger(tmp_path / "alpha_cycle.db")
        try:
            assert _advance(registry, lifecycle, cl, evaluation, "B3C-1").status == CYCLE_STATUS_ADVANCED
            # <= cursor
            again = _advance(registry, lifecycle, cl, evaluation, "B3C-1")
            assert again.status == "REJECTED"
            assert not again.appended
            # > cursor+1 (skip)
            skip = _advance(registry, lifecycle, cl, evaluation, "B3C-3")
            assert skip.status == "REJECTED"
            assert not skip.appended
            # invalid format
            for bad in ("B3C-0", "C1", "b3c-2", "B3C-x"):
                rejected = _advance(registry, lifecycle, cl, evaluation, bad)
                assert rejected.status == "REJECTED"
                assert not rejected.appended
            assert cl.count() == 1  # only the B3C-1 ADVANCED event
            assert cl.cursor() == "B3C-1"
        finally:
            lifecycle.close()


class TestBlockedPauseRerun:
    """E3a: unexplained repeat -> BLOCKED + cursor frozen + pause + rerun trace."""

    def _blocked_state(self, tmp_path):
        registry, lifecycle, evaluation = _seed_cycle1(tmp_path)
        cl = CycleLedger(tmp_path / "alpha_cycle.db")
        assert _advance(registry, lifecycle, cl, evaluation, "B3C-1").status == CYCLE_STATUS_ADVANCED
        _add_cycle2_content(registry, evaluation)
        _register_repeat(registry)
        return registry, lifecycle, evaluation, cl

    def test_unexplained_repeat_blocked_cursor_stays(self, tmp_path):
        registry, lifecycle, evaluation, cl = self._blocked_state(tmp_path)
        try:
            out = _advance(registry, lifecycle, cl, evaluation, "B3C-2")
            assert out.status == CYCLE_STATUS_BLOCKED
            assert out.appended
            assert out.cycle_start == BOUNDARY  # persisted boundary (BC-5)
            a = out.assertions["a_collision_justification"]
            assert a["ok"] is False
            assert "H08" in a["violations"]
            assert cl.cursor() == "B3C-1"  # BLOCKED never advances the cursor
            blocked = cl.latest_by_status(CYCLE_STATUS_BLOCKED)
            assert blocked is not None
            assert blocked.boundary is None  # no output boundary on BLOCKED
        finally:
            lifecycle.close()

    def test_next_cycle_rejected_while_paused(self, tmp_path):
        registry, lifecycle, evaluation, cl = self._blocked_state(tmp_path)
        try:
            _advance(registry, lifecycle, cl, evaluation, "B3C-2")
            skip = _advance(registry, lifecycle, cl, evaluation, "B3C-3")
            assert skip.status == "REJECTED"
            assert not skip.appended
            assert cl.count() == 2  # B3C-1 ADVANCED + B3C-2 BLOCKED
        finally:
            lifecycle.close()

    def test_rerun_same_cycle_still_blocked_trace_grows(self, tmp_path):
        registry, lifecycle, evaluation, cl = self._blocked_state(tmp_path)
        try:
            assert _advance(registry, lifecycle, cl, evaluation, "B3C-2").status == CYCLE_STATUS_BLOCKED
            rerun = _advance(registry, lifecycle, cl, evaluation, "B3C-2")
            assert rerun.status == CYCLE_STATUS_BLOCKED  # zero tolerance, still blocked
            assert cl.cursor() == "B3C-1"
            assert cl.count() == 3  # every rerun leaves an append-only trace
        finally:
            lifecycle.close()


class TestExtendsPrior:
    """E3b: a justified (EXTENDS_PRIOR) repeat advances."""

    def test_justified_repeat_advances(self, tmp_path):
        registry, lifecycle, evaluation = _seed_cycle1(tmp_path)
        cl = CycleLedger(tmp_path / "alpha_cycle.db")
        try:
            assert _advance(registry, lifecycle, cl, evaluation, "B3C-1").status == CYCLE_STATUS_ADVANCED
            _add_cycle2_content(registry, evaluation)  # H06 extends H02, H07 new source
            out = _advance(registry, lifecycle, cl, evaluation, "B3C-2")
            assert out.status == CYCLE_STATUS_ADVANCED
            assert out.assertions["a_collision_justification"]["ok"] is True
            assert cl.cursor() == "B3C-2"
            event = cl.latest_by_status(CYCLE_STATUS_ADVANCED)
            assert event is not None
            assert event.boundary is not None  # derived from the new terminal events
        finally:
            lifecycle.close()


class TestResolveRerun:
    """E3c: BLOCKED -> operator resolves -> rerun same cycle ADVANCED.

    Resolution semantics (B4 v0.1): an unexplained repeat can only be concluded
    into the cycle-1 window (append-only ledger records the explicit conclusion
    timestamp; no delete/supersede/archive in scope). The registry is then
    re-projected from the Lifecycle Ledger.
    """

    def test_blocked_then_resolved_rerun_advances(self, tmp_path):
        registry, lifecycle, evaluation = _seed_cycle1(tmp_path)
        cl = CycleLedger(tmp_path / "alpha_cycle.db")
        try:
            assert _advance(registry, lifecycle, cl, evaluation, "B3C-1").status == CYCLE_STATUS_ADVANCED
            _add_cycle2_content(registry, evaluation)
            _register_repeat(registry)
            record_validation_evidence(
                evaluation,
                _evidence("H08", ic_mean=0.01, verdict_status="backlog",
                          judgment="insufficient_evidence", timestamp="2026-08-02T10:30:00+00:00"),
                trace_id="c2-h08",
            )
            assert _advance(registry, lifecycle, cl, evaluation, "B3C-2").status == CYCLE_STATUS_BLOCKED

            # resolution: conclude the repeat into the cycle-1 window
            lifecycle.append(
                HypothesisTransitionEvent(
                    hypothesis_id="H08",
                    from_status="backlog",
                    to_status="killed",
                    reason=TransitionReason(
                        primary="REGIME_MISMATCH",
                        evidence="concluded: unexplained repeat of H02",
                    ),
                    timestamp="2026-08-02T08:30:00+00:00",  # < BOUNDARY
                )
            )
            rebuilt = restore_from_ledger(lifecycle)
            out = _advance(rebuilt, lifecycle, cl, evaluation, "B3C-2")
            assert out.status == CYCLE_STATUS_ADVANCED
            assert out.assertions["a_collision_justification"]["ok"] is True
            assert cl.cursor() == "B3C-2"
        finally:
            lifecycle.close()


class TestWarnOnly:
    # BC-3: B/C/D failures are recorded in assertions, never block advance.

    def test_b_fail_does_not_block(self, tmp_path):
        registry, lifecycle, evaluation = _seed_cycle1(tmp_path)
        cl = CycleLedger(tmp_path / "alpha_cycle.db")
        try:
            assert _advance(registry, lifecycle, cl, evaluation, "B3C-1").status == CYCLE_STATUS_ADVANCED
            _add_cycle2_content(registry, evaluation)  # H06 (extends H02), H07 (refs H01)
            # H08: no provenance reference to any cycle-1 verdict -> B FAIL only
            approve_draft(
                _draft(draft_id="DR-C2-3", source="open_interest", provenance=(),
                       description="new source, no provenance"),
                registry,
                author_of_record="analyst-1",
            )
            registry.update_status("H08", "validating", reason_primary="SAMPLE_INSUFFICIENT",
                                   evidence="n=120 < 200")
            registry.update_status("H08", "passed", reason_primary="GATE_PASSED",
                                   evidence="gate verdict=passed")
            record_validation_evidence(
                evaluation,
                _evidence("H08", ic_mean=0.12, verdict_status="passed", judgment="validated",
                          timestamp="2026-08-03T00:00:00+00:00"),
                trace_id="c2-h08",
            )
            out = _advance(registry, lifecycle, cl, evaluation, "B3C-2")
            assert out.status == CYCLE_STATUS_ADVANCED
            assert out.assertions["a_collision_justification"]["ok"] is True
            b = out.assertions["b_provenance_reference"]
            assert b["ok"] is False  # recorded, not blocking
            assert "H08" in b["violations"]  # no provenance -> warn-only violation
            assert "H06" not in b["violations"]  # justified references pass
        finally:
            lifecycle.close()

    def test_c_fail_does_not_block(self, tmp_path):
        # H01 transitioned beyond creation but has no validation evidence -> C FAIL
        lifecycle = LifecycleLedger(tmp_path / "life.db")
        registry = HypothesisRegistry(ledger=lifecycle)
        cl = CycleLedger(tmp_path / "alpha_cycle.db")
        try:
            for hyp in registry.all():
                if hyp.hypothesis_id == "H01":
                    registry.update_status("H01", "killed", reason_primary="REGIME_MISMATCH",
                                           evidence="no evidence chain")
            out = _advance(registry, lifecycle, cl, None, "B3C-1")
            assert out.status == CYCLE_STATUS_ADVANCED
            c = out.assertions["c_evidence_chain"]
            assert c["ok"] is False
        finally:
            lifecycle.close()


class TestDryRun:
    def test_dry_run_first_advance_creates_no_file(self, tmp_path):
        lifecycle = LifecycleLedger(tmp_path / "life.db")
        registry = HypothesisRegistry(ledger=lifecycle)
        db = tmp_path / "alpha_cycle.db"
        cl = CycleLedger(db)
        try:
            out = _advance(registry, lifecycle, cl, None, "B3C-1", dry_run=True)
            assert out.status == CYCLE_STATUS_ADVANCED
            assert not out.appended
            assert not db.exists()  # lazy store: reads never create the file
        finally:
            lifecycle.close()

    def test_dry_run_after_advance_does_not_append(self, tmp_path):
        registry, lifecycle, evaluation = _seed_cycle1(tmp_path)
        cl = CycleLedger(tmp_path / "alpha_cycle.db")
        try:
            assert _advance(registry, lifecycle, cl, evaluation, "B3C-1").status == CYCLE_STATUS_ADVANCED
            out = _advance(registry, lifecycle, cl, evaluation, "B3C-2", dry_run=True)
            assert out.status == CYCLE_STATUS_ADVANCED  # full decision computed
            assert not out.appended
            assert out.cursor_after == "B3C-1"  # dry-run never moves the cursor
            assert cl.count() == 1
        finally:
            lifecycle.close()


class TestEmptyCycleVacuous:
    def test_empty_cycle_vacuous_pass_boundary_unchanged(self, tmp_path):
        registry, lifecycle, evaluation = _seed_cycle1(tmp_path)
        cl = CycleLedger(tmp_path / "alpha_cycle.db")
        try:
            assert _advance(registry, lifecycle, cl, evaluation, "B3C-1").status == CYCLE_STATUS_ADVANCED
            # B3C-2 has no new activity: vacuous A/D pass + B empty-cycle semantics
            out = _advance(registry, lifecycle, cl, evaluation, "B3C-2")
            assert out.status == CYCLE_STATUS_ADVANCED
            assert out.assertions["a_collision_justification"]["ok"] is True
            event = cl.latest_by_status(CYCLE_STATUS_ADVANCED)
            assert event is not None
            assert event.boundary == BOUNDARY  # unchanged (no new terminal events)
        finally:
            lifecycle.close()
