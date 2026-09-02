"""T2 Wave D — Cross-State Invariant Contract tests (ADR-0515)."""

from __future__ import annotations

from types import SimpleNamespace

from sigforge.application.cross_state_invariant import (
    CrossStateSnapshot,
    evaluate_cross_state_invariants,
    evaluate_live_promotion,
    invariant_rejection_for,
    reconciliation_converged,
    snapshot_from_app,
)


def _snap(**kw) -> CrossStateSnapshot:
    base = dict(
        mode="live",
        safety_state="normal",
        submission_states=[],
        position_sync="synced",
        opens_blocked=False,
        readiness_ready=True,
    )
    base.update(kw)
    return CrossStateSnapshot(**base)


def test_non_live_is_not_bound_by_live_invariants() -> None:
    snap = _snap(mode="paper", safety_state="halted", submission_states=["unknown"])
    v = evaluate_cross_state_invariants(snap)
    assert v.ok is True
    assert v.violated == []


def test_live_all_predicates_true_ok() -> None:
    v = evaluate_cross_state_invariants(_snap())
    assert v.ok is True
    assert v.violated == []


def test_i1_live_requires_safety_normal() -> None:
    for bad in ("halted", "recovery", "emergency"):
        v = evaluate_cross_state_invariants(_snap(safety_state=bad))
        assert v.ok is False
        assert "I1" in v.violated


def test_i2_live_unknown_is_violation() -> None:
    v = evaluate_cross_state_invariants(_snap(submission_states=["unknown"]))
    assert v.ok is False
    assert "I2" in v.violated


def test_i2_live_submitting_is_violation() -> None:
    v = evaluate_cross_state_invariants(_snap(submission_states=["submitting"]))
    assert v.ok is False
    assert "I2" in v.violated


def test_i2_unknown_submission_data_is_fail_closed() -> None:
    v = evaluate_cross_state_invariants(_snap(submission_states=None))
    assert v.ok is False
    assert "I2" in v.violated


def test_i3_live_requires_position_synced() -> None:
    v = evaluate_cross_state_invariants(_snap(position_sync="pending"))
    assert v.ok is False
    assert "I3" in v.violated


def test_i3_live_opens_blocked_is_violation() -> None:
    v = evaluate_cross_state_invariants(_snap(opens_blocked=True))
    assert v.ok is False
    assert "I3" in v.violated


def test_i4_live_requires_readiness_ready() -> None:
    v = evaluate_cross_state_invariants(_snap(readiness_ready=False))
    assert v.ok is False
    assert "I4" in v.violated


def test_i5_promotion_requires_all_predicates() -> None:
    assert evaluate_live_promotion(_snap()).ok is True
    assert evaluate_live_promotion(_snap(safety_state="halted")).ok is False
    assert evaluate_live_promotion(_snap(submission_states=["unknown"])).ok is False
    assert evaluate_live_promotion(_snap(position_sync="pending")).ok is False
    assert evaluate_live_promotion(_snap(readiness_ready=False)).ok is False


def test_i6_violation_rejects_intent_and_fail_closed() -> None:
    verdict = evaluate_cross_state_invariants(_snap(safety_state="halted"))
    rejection = invariant_rejection_for(verdict, intent_id="i-1")
    assert rejection.reason == "cross_state_invariant_violation"
    assert rejection.intent_id == "i-1"
    assert rejection.opens_blocked is True
    assert rejection.alert is True
    assert rejection.violated == ["I1"]


def test_reconciliation_only_convergence() -> None:
    assert reconciliation_converged([]) is True
    assert reconciliation_converged(["reserved", "submitted", "failed"]) is True
    assert reconciliation_converged(["unknown"]) is False
    assert reconciliation_converged(["submitting"]) is False
    assert reconciliation_converged(None) is False


def test_restart_fresh_state_is_converged() -> None:
    snap = _snap(submission_states=[], position_sync="synced")
    assert evaluate_cross_state_invariants(snap).ok is True


def test_duplicate_callback_does_not_create_unknown() -> None:
    snap = _snap(submission_states=["submitted"])
    assert evaluate_cross_state_invariants(snap).ok is True


def test_snapshot_from_app_wires_readiness_consumer() -> None:
    # LIVE snapshot with no explicit submission/position data is fail-closed:
    # readiness consumer is wired via current_readiness_verdict (not eligible
    # today) and unknown execution state is a violation.
    app = SimpleNamespace(
        mode="live",
        mode_runtime=SimpleNamespace(
            context=SimpleNamespace(mode="live", trading_state="normal")
        ),
    )
    snap = snapshot_from_app(app)
    verdict = evaluate_cross_state_invariants(snap)
    assert verdict.ok is False
    assert "I2" in verdict.violated
    assert "I4" in verdict.violated


def test_startup_evaluation_fail_closed_for_live() -> None:
    from sigforge.application.cross_state_invariant import evaluate_startup_invariants

    app = SimpleNamespace(mode="live")
    verdict = evaluate_startup_invariants(app)
    assert verdict.ok is False  # missing data => fail-closed, not warning

    app2 = SimpleNamespace(mode="paper")
    assert evaluate_startup_invariants(app2).ok is True
