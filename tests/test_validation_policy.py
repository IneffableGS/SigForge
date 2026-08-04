"""Tests for ValidationPolicy (ADR-EP1 #4 / AD-4) — I8."""
from __future__ import annotations

import pytest

from sigforge.layer7_evolution.alpha.governance import (
    CALMAR_MIN,
    IC_IR_MIN,
    IC_MEAN_MIN,
    MAX_DD_MAX,
    SHARPE_MIN,
)
from sigforge.layer7_evolution.alpha.policy import ValidationPolicy
from sigforge.layer7_evolution.alpha.spec import IcMethod

_POLICY = ValidationPolicy()


class TestValidationPolicyDefaults:
    def test_sample_thresholds(self):
        assert _POLICY.computation_min_samples == 3
        assert _POLICY.judgment_min_samples == 200
        assert _POLICY.window_min_samples == 10
        assert _POLICY.decay_window_days == 30

    def test_ic_thresholds_per_method(self):
        assert _POLICY.ic_mean_min_for(IcMethod.CROSS_SECTIONAL_PEARSON) == 0.02
        assert _POLICY.ic_mean_min_for(IcMethod.DIRECTIONAL_PEARSON) == 0.02
        assert _POLICY.ic_ir_min_for(IcMethod.CROSS_SECTIONAL_PEARSON) == 0.3
        assert _POLICY.ic_ir_min_for(IcMethod.DIRECTIONAL_PEARSON) == 0.3

    def test_defaults_match_governance_constants(self):
        # drift guard: governance.py must be sourced from the same policy
        assert IC_MEAN_MIN == _POLICY.ic_mean_min_for(IcMethod.CROSS_SECTIONAL_PEARSON)
        assert IC_IR_MIN == _POLICY.ic_ir_min_for(IcMethod.CROSS_SECTIONAL_PEARSON)
        assert SHARPE_MIN == _POLICY.sharpe_min
        assert MAX_DD_MAX == _POLICY.max_dd_max
        assert CALMAR_MIN == _POLICY.calmar_min

    def test_methods_without_override_fall_back_to_default(self):
        assert _POLICY.ic_mean_min_for("unknown_method") == 0.02  # type: ignore[arg-type]


class TestValidationPolicyValidation:
    def test_zero_judgment_samples_rejected(self):
        with pytest.raises(ValueError):
            ValidationPolicy(judgment_min_samples=0)

    def test_zero_computation_samples_rejected(self):
        with pytest.raises(ValueError):
            ValidationPolicy(computation_min_samples=0)

    def test_zero_window_samples_rejected(self):
        with pytest.raises(ValueError):
            ValidationPolicy(window_min_samples=0)

    def test_empty_ic_thresholds_rejected(self):
        with pytest.raises(ValueError):
            ValidationPolicy(ic_mean_min={})

    def test_override_per_method(self):
        p = ValidationPolicy(
            ic_mean_min={
                IcMethod.CROSS_SECTIONAL_PEARSON: 0.02,
                IcMethod.DIRECTIONAL_PEARSON: 0.05,
            }
        )
        assert p.ic_mean_min_for(IcMethod.CROSS_SECTIONAL_PEARSON) == 0.02
        assert p.ic_mean_min_for(IcMethod.DIRECTIONAL_PEARSON) == 0.05
