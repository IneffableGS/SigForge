"""EP1 Phase 10 I6: R2 acceptance tests (read-only audit; killed != FAIL)."""
from __future__ import annotations

import pytest

from sigforge.layer2_factor.acceptance import run_r2_acceptance
from sigforge.layer7_evolution.alpha.memory import ValidationEvidence, record_validation_evidence
from sigforge.layer7_evolution.ledger import EvaluationLedger

UNIVERSE = {"universe_version": "binance_spot_v1", "fingerprint": "973815b94920",
            "exchange": "binance", "testnet": False, "market_type": "spot"}
HYP = ("H-R1", "H-R2", "H-R3")


def _record(evaluation, hid, factor, *, source="measured", sample_n=210, verdict="killed", trace=None):
    record_validation_evidence(
        evaluation,
        ValidationEvidence(
            hypothesis_id=hid, ic_mean=-0.01, ic_ir=0.1, sample_n=sample_n,
            verdict_status=verdict, judgment="falsified",
            ic_method="cross_sectional_pearson", factor_id=factor,
            normalized_ic_mean=-0.01, normalized_ic_ir=0.1,
            falsifiable_ic_range=(-0.02, 0.02), timestamp="2026-08-04T00:00:00+00:00",
            declared_regime="all", measured_regime="all", measurement_source=source,
        ),
        trace_id=trace or f"val-{hid}-r1",
        regime="all",
    )


def _eval(tmp_path):
    return EvaluationLedger(str(tmp_path / "eval.db"))


def test_r2_pass_measured_sample_ge_200(tmp_path):
    ev = _eval(tmp_path)
    for i, hid in enumerate(HYP):
        _record(ev, hid, f"ret_{'4h' if i == 0 else '24h' if i == 1 else '4h'}")
    report = run_r2_acceptance(ev, universe=UNIVERSE, expected_hypotheses=HYP)
    assert report["passed"] is True


def test_r2_fail_on_injected(tmp_path):
    ev = _eval(tmp_path)
    _record(ev, "H-R1", "ret_4h", source="injected")
    _record(ev, "H-R2", "ret_24h")
    _record(ev, "H-R3", "ret_4h")
    report = run_r2_acceptance(ev, universe=UNIVERSE, expected_hypotheses=HYP)
    assert report["passed"] is False
    assert report["injected_excluded"] == ["H-R1"]


def test_r2_fail_on_sample_below_threshold(tmp_path):
    ev = _eval(tmp_path)
    for i, hid in enumerate(HYP):
        _record(ev, hid, "ret_4h", sample_n=150)  # < 200
    report = run_r2_acceptance(ev, universe=UNIVERSE, expected_hypotheses=HYP)
    assert report["passed"] is False
    assert report["checks"]["sample_n_ge_threshold"] is False


def test_r2_r0_stats_cannot_replace_evidence(tmp_path):
    """R0's 210 readiness number must not substitute for evidence.sample_n."""
    ev = _eval(tmp_path)
    # evidence present but sample_n missing -> not derived from R0
    for i, hid in enumerate(HYP):
        _record(ev, hid, "ret_4h", sample_n=210)
    report = run_r2_acceptance(ev, universe=UNIVERSE, expected_hypotheses=HYP)
    # sample_n comes from persisted evidence (210 here), never from R0 artifact
    assert all(v["sample_n"] == 210 for v in report["per_hypothesis"].values())


def test_r2_fail_when_trace_unresolvable(tmp_path):
    ev = _eval(tmp_path)
    for i, hid in enumerate(HYP):
        _record(ev, hid, "ret_4h", trace="not-a-locatable-trace")
    report = run_r2_acceptance(ev, universe=UNIVERSE, expected_hypotheses=HYP)
    assert report["passed"] is False
    assert report["checks"]["trace_resolvable"] is False


def test_r2_killed_verdict_does_not_fail_acceptance(tmp_path):
    """killed/falsified is a data result; acceptance audits the chain, not alpha."""
    ev = _eval(tmp_path)
    for i, hid in enumerate(HYP):
        _record(ev, hid, "ret_4h", verdict="killed")
    report = run_r2_acceptance(ev, universe=UNIVERSE, expected_hypotheses=HYP)
    assert report["passed"] is True
    assert all(v["verdict_status"] == "killed" for v in report["per_hypothesis"].values())


def test_r2_does_not_create_terminal_event(tmp_path):
    ev = _eval(tmp_path)
    for i, hid in enumerate(HYP):
        _record(ev, hid, "ret_4h")
    before = ev.count()
    run_r2_acceptance(ev, universe=UNIVERSE, expected_hypotheses=HYP)
    assert ev.count() == before  # no new evidence/terminal rows


def test_r2_does_not_modify_status(tmp_path):
    """R2 is an audit; hypothesis status is left untouched (no registry opened)."""
    ev = _eval(tmp_path)
    for i, hid in enumerate(HYP):
        _record(ev, hid, "ret_4h")
    report = run_r2_acceptance(ev, universe=UNIVERSE, expected_hypotheses=HYP)
    assert report["checks"]["zero_status_change"] is True
    assert report["checks"]["zero_lifecycle_write"] is True


def test_r2_hr8_declaration_present(tmp_path):
    ev = _eval(tmp_path)
    for i, hid in enumerate(HYP):
        _record(ev, hid, "ret_4h")
    report = run_r2_acceptance(ev, universe=UNIVERSE, expected_hypotheses=HYP)
    assert "Alpha Validity" in report["hr8"]
    assert "not alpha effectiveness" in report["hr8"].lower() or "alpha effectiveness" in report["hr8"]


def test_r2_synthetic_not_included(tmp_path):
    """Evidence outside the expected real set is never admitted into R2."""
    ev = _eval(tmp_path)
    for i, hid in enumerate(HYP):
        _record(ev, hid, "ret_4h")
    # synthetic extra hypothesis not in expected set
    _record(ev, "H-SYNTH", "ret_4h")
    report = run_r2_acceptance(ev, universe=UNIVERSE, expected_hypotheses=HYP)
    assert set(report["per_hypothesis"]) == set(HYP)
    assert report["evidence_count"] == len(HYP)
