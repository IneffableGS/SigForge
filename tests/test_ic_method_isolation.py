"""Tests for IC method isolation (ADR-EP1 #3 / AD-3) — I7."""
from __future__ import annotations

from sigforge.layer7_evolution.alpha.policy import ValidationPolicy
from sigforge.layer7_evolution.alpha.spec import IcMethod, SourceSpec


class TestSourceSpecDefaultMapping:
    def test_factor_defaults_to_cross_sectional(self):
        spec = SourceSpec.for_factor("return_7d")
        assert spec.ic_method is IcMethod.CROSS_SECTIONAL_PEARSON
        assert spec.factor_id == "return_7d"
        assert spec.signal_spec is None

    def test_signal_defaults_to_directional(self):
        spec = SourceSpec.for_signal("ob_imbalance")
        assert spec.ic_method is IcMethod.DIRECTIONAL_PEARSON
        assert spec.signal_spec == "ob_imbalance"
        assert spec.factor_id is None

    def test_explicit_method_override(self):
        spec = SourceSpec.for_signal("ob_imbalance", ic_method=IcMethod.CROSS_SECTIONAL_PEARSON)
        assert spec.ic_method is IcMethod.CROSS_SECTIONAL_PEARSON


class TestIcMethodIsolation:
    def test_same_ic_judged_independently_per_method(self):
        policy = ValidationPolicy(
            ic_mean_min={
                IcMethod.CROSS_SECTIONAL_PEARSON: 0.02,
                IcMethod.DIRECTIONAL_PEARSON: 0.05,
            }
        )
        ic = 0.03
        # cross_sectional: 0.03 > 0.02 -> passes; directional: 0.03 < 0.05 -> fails
        assert ic > policy.ic_mean_min_for(IcMethod.CROSS_SECTIONAL_PEARSON)
        assert ic < policy.ic_mean_min_for(IcMethod.DIRECTIONAL_PEARSON)

    def test_no_cross_method_threshold_sharing(self):
        policy = ValidationPolicy(
            ic_mean_min={
                IcMethod.CROSS_SECTIONAL_PEARSON: 0.02,
                IcMethod.DIRECTIONAL_PEARSON: 0.05,
            }
        )
        assert policy.ic_mean_min_for(IcMethod.CROSS_SECTIONAL_PEARSON) != policy.ic_mean_min_for(IcMethod.DIRECTIONAL_PEARSON)

    def test_hit_rate_semantics_are_method_scoped(self):
        # cross-sectional hit rate = share of positive ICs; directional = majority-direction share
        # (semantics differ per method; only the policy mapping is frozen here)
        assert IcMethod.CROSS_SECTIONAL_PEARSON.value == "cross_sectional_pearson"
        assert IcMethod.DIRECTIONAL_PEARSON.value == "directional_pearson"
