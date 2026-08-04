"""Tests for ValidationSpec / SourceSpec contract (ADR-EP1 #1 / AD-1) — I4."""
from __future__ import annotations

import pytest

from sigforge.layer7_evolution.alpha.hypothesis_registry import AlphaHypothesis, HypothesisRegistry
from sigforge.layer7_evolution.alpha.policy import ValidationPolicy
from sigforge.layer7_evolution.alpha.spec import IcMethod, SourceSpec, ValidationSpec

_POLICY = ValidationPolicy()


def _hyp(**overrides) -> AlphaHypothesis:
    data = dict(
        hypothesis_id="H01",
        name="Funding Extreme Mean Reversion",
        source="funding_zscore",
        expected_direction="long",
        effective_regime="all",
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="IC consistently negative for 200+ samples in OOS",
    )
    data.update(overrides)
    return AlphaHypothesis(**data)


class TestIcMethod:
    def test_enum_values(self):
        assert IcMethod.CROSS_SECTIONAL_PEARSON.value == "cross_sectional_pearson"
        assert IcMethod.DIRECTIONAL_PEARSON.value == "directional_pearson"


class TestSourceSpec:
    def test_requires_ic_method(self):
        with pytest.raises(TypeError):
            SourceSpec(factor_id="return_7d")  # missing ic_method -> no silent default

    def test_requires_factor_or_signal(self):
        with pytest.raises(ValueError):
            SourceSpec(ic_method=IcMethod.CROSS_SECTIONAL_PEARSON)

    def test_rejects_both_factor_and_signal(self):
        with pytest.raises(ValueError):
            SourceSpec(
                ic_method=IcMethod.CROSS_SECTIONAL_PEARSON,
                factor_id="return_7d",
                signal_spec="ob_imbalance",
            )

    def test_accepts_factor_spec(self):
        spec = SourceSpec(ic_method=IcMethod.CROSS_SECTIONAL_PEARSON, factor_id="return_7d")
        assert spec.factor_id == "return_7d"
        assert spec.signal_spec is None
        assert spec.ic_method is IcMethod.CROSS_SECTIONAL_PEARSON

    def test_accepts_signal_spec(self):
        spec = SourceSpec(ic_method=IcMethod.DIRECTIONAL_PEARSON, signal_spec="ob_imbalance")
        assert spec.signal_spec == "ob_imbalance"
        assert spec.factor_id is None


class TestValidationSpec:
    def test_from_hypothesis_carries_contract(self):
        hyp = _hyp()
        source = SourceSpec(ic_method=IcMethod.CROSS_SECTIONAL_PEARSON, factor_id="funding_rate")
        spec = ValidationSpec.from_hypothesis(hyp, source_spec=source, policy=_POLICY)
        assert spec.hypothesis_id == "H01"
        assert spec.expected_direction == "long"
        assert spec.falsifiable_ic_range == (-0.02, 0.02)
        assert spec.invalidation_condition == "IC consistently negative for 200+ samples in OOS"
        assert spec.effective_regime == "all"
        assert spec.source_spec is source
        assert spec.policy is _POLICY

    def test_from_registry_hypothesis(self):
        reg = HypothesisRegistry()
        hyp = reg.get("H05")
        assert hyp is not None
        spec = ValidationSpec.from_hypothesis(
            hyp,
            source_spec=SourceSpec(ic_method=IcMethod.DIRECTIONAL_PEARSON, signal_spec="news_sentiment"),
            policy=_POLICY,
        )
        assert spec.expected_direction == "short"  # H05 is a short-direction hypothesis

    def test_requires_source_spec_and_policy(self):
        hyp = _hyp()
        with pytest.raises(TypeError):
            ValidationSpec.from_hypothesis(hyp)  # missing keyword-only args
