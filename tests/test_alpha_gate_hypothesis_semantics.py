"""Spec-driven hypothesis gate semantics (ADR-EP1 AD-2 / I6).

Three-valued judgment space: falsified / validated / insufficient_evidence,
mapped to killed / passed / backlog. Judged in the canonical
(direction-normalized) domain; falsifiable_ic_range is consumed.
"""
from __future__ import annotations

import pytest

from sigforge.layer7_evolution.alpha.governance import evaluate_gate, evaluate_hypothesis_gate
from sigforge.layer7_evolution.alpha.hypothesis_registry import AlphaHypothesis
from sigforge.layer7_evolution.alpha.policy import ValidationPolicy
from sigforge.layer7_evolution.alpha.scorecard import AlphaScorecard
from sigforge.layer7_evolution.alpha.spec import IcMethod, SourceSpec, ValidationSpec


def _hypothesis(*, expected_direction: str, falsifiable_ic_range=(-0.02, 0.02), hypothesis_id="T") -> AlphaHypothesis:
    return AlphaHypothesis(
        hypothesis_id=hypothesis_id,
        name="semantic probe",
        source="probe",
        expected_direction=expected_direction,  # type: ignore[arg-type]
        effective_regime="all",
        falsifiable_ic_range=falsifiable_ic_range,
        invalidation_condition="noise-band or wrong-direction IC",
    )


def _spec(hyp, *, method=IcMethod.CROSS_SECTIONAL_PEARSON, policy=None) -> ValidationSpec:
    return ValidationSpec(
        hypothesis=hyp,
        source_spec=SourceSpec(ic_method=method, factor_id="probe_factor"),
        policy=policy or ValidationPolicy(),
    )


def _card(**kw) -> AlphaScorecard:
    base = dict(
        hypothesis_id="T", ic_mean=0.05, ic_ir=0.5, sharpe=1.5,
        max_dd=0.10, calmar=0.8, stability=0.9, decay=None,
        sharpe_annualized=2.0, calmar_annualized=1.5,
        execution_quality=None,
        sample_n=250, is_oos="OOS",
    )
    base.update(kw)
    return AlphaScorecard(**base)


class TestDirectionNormalization:
    def test_short_strong_negative_ic_is_validated(self):
        # raw IC=-0.03 on a SHORT hypothesis is strong evidence (normalized +0.03)
        v = evaluate_hypothesis_gate(
            _card(ic_mean=-0.03, ic_ir=-0.5),
            _spec(_hypothesis(expected_direction="short")),
        )
        assert v.judgment == "validated"
        assert v.status == "passed"
        assert v.failed_checks == []

    def test_short_positive_ic_wrong_direction_is_falsified(self):
        # positive raw IC on SHORT means the hypothesis points the wrong way
        v = evaluate_hypothesis_gate(
            _card(ic_mean=0.05, ic_ir=0.5),
            _spec(_hypothesis(expected_direction="short")),
        )
        assert v.judgment == "falsified"
        assert v.status == "killed"
        assert "falsifiable_ic_range" in v.failed_checks

    def test_long_positive_ic_is_validated(self):
        v = evaluate_hypothesis_gate(
            _card(ic_mean=0.05, ic_ir=0.5),
            _spec(_hypothesis(expected_direction="long")),
        )
        assert v.judgment == "validated"
        assert v.status == "passed"


class TestFalsifiableIcRange:
    def test_ic_inside_noise_band_is_falsified(self):
        v = evaluate_hypothesis_gate(
            _card(ic_mean=0.005, ic_ir=0.1),
            _spec(_hypothesis(expected_direction="long")),
        )
        assert v.judgment == "falsified"
        assert v.status == "killed"
        assert "falsifiable_ic_range" in v.failed_checks

    def test_outside_band_but_below_threshold_still_killed(self):
        # band (-0.01, 0.01): 0.015 is outside in the correct direction,
        # but ic_mean threshold (0.02) still applies as a second layer.
        v = evaluate_hypothesis_gate(
            _card(ic_mean=0.015, ic_ir=0.5),
            _spec(_hypothesis(expected_direction="long", falsifiable_ic_range=(-0.01, 0.01))),
        )
        assert v.judgment == "falsified"
        assert v.status == "killed"
        assert "ic_mean" in v.failed_checks

    def test_zero_range_is_threshold_escape_hatch(self):
        # falsifiable_ic_range=(0,0) = unfalsifiable by band; thresholds judge alone
        spec = _spec(_hypothesis(expected_direction="long", falsifiable_ic_range=(0, 0)))
        low = evaluate_hypothesis_gate(_card(ic_mean=0.005, ic_ir=0.5), spec)
        assert low.judgment == "falsified"
        assert "ic_mean" in low.failed_checks
        high = evaluate_hypothesis_gate(_card(ic_mean=0.05, ic_ir=0.5), spec)
        assert high.judgment == "validated"
        assert high.status == "passed"


class TestInsufficientEvidence:
    def test_sample_below_judgment_threshold_is_insufficient(self):
        v = evaluate_hypothesis_gate(
            _card(sample_n=50, ic_mean=0.05),
            _spec(_hypothesis(expected_direction="long")),
        )
        assert v.judgment == "insufficient_evidence"
        assert v.status == "backlog"
        assert "sample_n" in v.failed_checks

    def test_missing_metric_is_insufficient(self):
        v = evaluate_hypothesis_gate(
            _card(calmar_annualized=None),
            _spec(_hypothesis(expected_direction="long")),
        )
        assert v.judgment == "insufficient_evidence"
        assert v.status == "backlog"
        assert "calmar_annualized" in v.failed_checks

    def test_min_sample_n_override_respected(self):
        v = evaluate_hypothesis_gate(
            _card(sample_n=50, ic_mean=0.05),
            _spec(_hypothesis(expected_direction="long")),
            min_sample_n=40,
        )
        assert v.judgment == "validated"


class TestMethodIsolatedThresholds:
    def test_directional_policy_threshold_applied(self):
        policy = ValidationPolicy(
            ic_mean_min={
                IcMethod.CROSS_SECTIONAL_PEARSON: 0.02,
                IcMethod.DIRECTIONAL_PEARSON: 0.05,
            }
        )
        spec = _spec(
            _hypothesis(expected_direction="long"),
            method=IcMethod.DIRECTIONAL_PEARSON,
            policy=policy,
        )
        v = evaluate_hypothesis_gate(_card(ic_mean=0.03, ic_ir=0.5), spec)
        assert v.judgment == "falsified"
        assert "ic_mean" in v.failed_checks


class TestNeutralDirection:
    def test_neutral_canonical_identity(self):
        spec = _spec(_hypothesis(expected_direction="neutral"))
        pos = evaluate_hypothesis_gate(_card(ic_mean=0.05), spec)
        assert pos.judgment == "validated"
        neg = evaluate_hypothesis_gate(_card(ic_mean=-0.05, ic_ir=-0.5), spec)
        assert neg.judgment == "falsified"


class TestLegacyGateUnchanged:
    """evaluate_gate stays direction-blind (dual-path principle); new code must
    use evaluate_hypothesis_gate."""

    def test_legacy_sample_insufficient_is_backlog(self):
        v = evaluate_gate(_card(sample_n=50), min_sample_n=200)
        assert v.status == "backlog"
        assert v.judgment is None

    def test_legacy_short_negative_ic_still_killed(self):
        # direction-blind legacy: negative IC on SHORT is still killed
        v = evaluate_gate(_card(ic_mean=-0.03, ic_ir=-0.5), min_sample_n=200)
        assert v.status == "killed"
        assert "ic_mean" in v.failed_checks


class TestAnnualizedRiskBasis:
    """HG-OI02-1026: the canonical gate judges annualized Sharpe / Calmar."""

    def test_annualized_below_threshold_is_killed(self):
        v = evaluate_hypothesis_gate(_card(sharpe_annualized=1.2), _spec(_hypothesis(expected_direction="long")))
        assert v.status == "killed" and "sharpe_annualized" in v.failed_checks
        v = evaluate_hypothesis_gate(_card(calmar_annualized=0.6), _spec(_hypothesis(expected_direction="long")))
        assert v.status == "killed" and "calmar_annualized" in v.failed_checks

    def test_unknown_annualization_is_insufficient_never_a_pass(self):
        v = evaluate_hypothesis_gate(_card(sharpe_annualized=None, calmar_annualized=None),
                                     _spec(_hypothesis(expected_direction="long")))
        assert v.status == "backlog" and v.judgment == "insufficient_evidence"
        assert set(v.missing_metrics) == {"sharpe_annualized", "calmar_annualized"}

    def test_per_period_basis_reproduces_the_old_rule(self):
        old = ValidationPolicy(risk_metric_basis="per_period")
        # per-period Sharpe 0.155 (the H06/H07 market series) fails the old 1.0 rule
        v = evaluate_hypothesis_gate(_card(sharpe=0.155, sharpe_annualized=7.27), _spec(_hypothesis(expected_direction="long"), policy=old))
        assert v.status == "killed" and "sharpe" in v.failed_checks
        assert evaluate_hypothesis_gate(_card(sharpe=0.155, sharpe_annualized=7.27), _spec(_hypothesis(expected_direction="long"))).status == "passed"

    def test_policy_rejects_an_unknown_basis(self):
        with pytest.raises(ValueError):
            ValidationPolicy(risk_metric_basis="weekly")
