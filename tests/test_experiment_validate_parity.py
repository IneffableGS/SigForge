"""B3-I5: validate_step parity vs scripts/a2_exit_gate.validate() (ADR-B3 v0.3 BE-1 / B3-E5).

Parity scope (B3 Implementation Plan 评审点①/②): gate_status / judgment /
ic_mean / normalized_ic_mean / sample_n / transition shape / ledger rows are
compared field-for-field against the a2 harness for verdict-consistent cases
(H01 passed, H02 killed). Reason_primary parity is asserted only where the a2
fixture's reason map is semantic-consistent; H05's REGIME_MISMATCH is
fixture-specific and excluded from reason comparison.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.a2_exit_gate import RETURNS, _ics, validate as a2_validate

from sigforge.layer7_evolution.alpha.experiment import validate_step
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.memory import load_validation_evidence
from sigforge.layer7_evolution.ledger import EvaluationLedger

# a2 fixture: (hypothesis_id, expected gate status, ic mean, ic std, fixed seed)
PARITY_CASES = [
    ("H01", "passed", 0.10, 0.008, 11),  # normalized IC outside band, thresholds pass
    ("H02", "killed", 0.005, 0.003, 22),  # inside noise band -> falsified
]


def _fixture(root: Path, tag: str):
    root.mkdir(parents=True, exist_ok=True)
    lifecycle = LifecycleLedger(root / f"lifecycle_{tag}.db")
    registry = HypothesisRegistry(ledger=lifecycle)
    evaluation = EvaluationLedger(root / f"eval_{tag}.db")
    return lifecycle, registry, evaluation


@pytest.mark.parametrize("hypothesis_id,expected,ic_mean,ic_std,seed", PARITY_CASES)
def test_validate_step_parity_with_a2(
    tmp_path: Path, hypothesis_id: str, expected: str, ic_mean: float, ic_std: float, seed: int
):
    ics = _ics(seed, ic_mean, ic_std)

    life_a, reg_a, eval_a = _fixture(tmp_path, "a2")
    try:
        a2 = a2_validate(reg_a, eval_a, hypothesis_id, ics=ics, expected_status=expected)
        events_a = [
            (e.from_status, e.to_status, e.reason.primary) for e in life_a.events(hypothesis_id)
        ]
    finally:
        life_a.close()

    life_b, reg_b, eval_b = _fixture(tmp_path, "b3")
    try:
        b3 = validate_step(reg_b, eval_b, hypothesis_id, ics=ics, window_returns=RETURNS)
        events_b = [
            (e.from_status, e.to_status, e.reason.primary) for e in life_b.events(hypothesis_id)
        ]
    finally:
        life_b.close()

    for key in ("gate_status", "judgment", "ic_mean", "normalized_ic_mean", "sample_n"):
        assert b3[key] == a2[key], key
    # transition shape + reasons identical (H01/H02 reasons are semantic-consistent)
    assert events_b == events_a
    assert b3["status_after"] == expected
    assert b3["reason_primary"] == events_a[-1][2]


class TestValidateStepSemantics:
    def test_wrong_side_kill_uses_frozen_reason_mapping(self, tmp_path: Path):
        # H05: expected SHORT, positive raw IC -> canonical IC on wrong side -> killed.
        # The a2 harness hard-codes REGIME_MISMATCH for H05 (fixture-specific);
        # the B3 semantic mapping stays IC_BELOW_RANGE (plan 评审点①).
        lifecycle, registry, evaluation = _fixture(tmp_path, "sem")
        try:
            result = validate_step(registry, evaluation, "H05", ics=_ics(33, 0.05, 0.005), window_returns=RETURNS)
            assert result["gate_status"] == "killed"
            assert result["judgment"] == "falsified"
            assert result["reason_primary"] == "IC_BELOW_RANGE"
            assert registry.get("H05").status == "killed"
        finally:
            lifecycle.close()

    def test_backlog_keeps_validating(self, tmp_path: Path):
        # sample_n (50) < judgment_min_samples (200) -> backlog: evidence recorded,
        # hypothesis stays validating, no terminal event.
        lifecycle, registry, evaluation = _fixture(tmp_path, "backlog")
        try:
            result = validate_step(registry, evaluation, "H03", ics=_ics(44, 0.05, 0.005, n=50), window_returns=RETURNS)
            assert result["gate_status"] == "backlog"
            assert result["judgment"] == "insufficient_evidence"
            assert result["status_after"] == "validating"
            assert result["reason_primary"] is None
            events = [(e.from_status, e.to_status) for e in lifecycle.events("H03")]
            assert events == [("", "backlog"), ("backlog", "validating")]
            records = load_validation_evidence(evaluation).get("H03", [])
            assert len(records) == 1
            assert records[0].verdict_status == "backlog"
        finally:
            lifecycle.close()

    def test_records_evidence(self, tmp_path: Path):
        lifecycle, registry, evaluation = _fixture(tmp_path, "ev")
        try:
            validate_step(registry, evaluation, "H01", ics=_ics(11, 0.10, 0.008), window_returns=RETURNS)
            records = load_validation_evidence(evaluation).get("H01", [])
            assert len(records) == 1
            assert records[0].verdict_status == "passed"
            assert records[0].judgment == "validated"
        finally:
            lifecycle.close()

    def test_unknown_hypothesis_raises(self, tmp_path: Path):
        lifecycle, registry, evaluation = _fixture(tmp_path, "unk")
        try:
            with pytest.raises(RuntimeError):
                validate_step(registry, evaluation, "H99", ics=[0.1] * 250, window_returns=RETURNS)
        finally:
            lifecycle.close()