"""Tests for ClaimPolicy v1 (ADR-0514 / EP1 Phase 11 I1).

ClaimPolicy v1 is an INDEPENDENT claim plane: it must not import or modify
ValidationPolicy and must not carry per-ic_method thresholds (CPOL-V1).
"""

from __future__ import annotations

import pathlib

import pytest

import sigforge.layer7_evolution.alpha.claim_policy as claim_policy_module
from sigforge.layer7_evolution.alpha.claim_policy import ClaimPolicy


def test_defaults_frozen() -> None:
    policy = ClaimPolicy()
    assert policy.sample_n_min == 200
    assert policy.ic_ir_min == 0.30
    assert policy.hit_rate_min == 0.52
    assert policy.stability_min == 0.60
    assert policy.ci_level == 0.95
    assert policy.ci_lower_bound_min == 0.0
    assert policy.min_oos_cycles == 3
    assert policy.bootstrap_r == 5000
    assert policy.version == "claim_policy_v1"


def test_no_ic_method_dimension() -> None:
    policy = ClaimPolicy()
    with pytest.raises(AttributeError):
        _ = policy.ic_method
    with pytest.raises(AttributeError):
        _ = policy.ic_mean_min


@pytest.mark.parametrize(
    "kwargs",
    [
        {"sample_n_min": 0},
        {"ic_ir_min": -0.1},
        {"hit_rate_min": -0.01},
        {"stability_min": -0.01},
        {"min_oos_cycles": 2},
        {"ci_level": 0.0},
        {"ci_level": 1.0},
        {"bootstrap_r": 0},
    ],
)
def test_invalid_bounds_raise(kwargs: dict) -> None:
    with pytest.raises(ValueError):
        ClaimPolicy(**kwargs)


def test_does_not_import_validation_policy() -> None:
    module_path = pathlib.Path(claim_policy_module.__file__)
    source = module_path.read_text(encoding="utf-8")
    assert "ValidationPolicy" not in source
