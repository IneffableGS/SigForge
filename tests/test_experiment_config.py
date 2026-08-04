"""B3-I1: ExperimentConfig contract (ADR-B3 v0.3 BE-2 / BE-3 / BE-8)."""
from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from sigforge.layer7_evolution.alpha.experiment import ExperimentConfig


class TestExperimentConfigDefaults:
    def test_defaults_frozen_serial(self):
        cfg = ExperimentConfig()
        assert cfg.min_interval_seconds == 0.0
        assert cfg.max_concurrent_cycles == 1
        assert cfg.max_rounds == 1

    def test_frozen_immutable(self):
        cfg = ExperimentConfig()
        with pytest.raises(FrozenInstanceError):
            cfg.max_rounds = 2  # type: ignore[misc]

    def test_budget_stays_on_directive_not_config(self):
        # budget remains a ResearchDirective field (research_directive.py:34);
        # ExperimentConfig carries no budget (BE-8 count semantics, no new field).
        assert not hasattr(ExperimentConfig(), "budget")


class TestExperimentConfigValidation:
    def test_negative_interval_rejected(self):
        with pytest.raises(ValueError):
            ExperimentConfig(min_interval_seconds=-1.0)

    def test_concurrency_greater_than_one_rejected(self):
        with pytest.raises(ValueError):
            ExperimentConfig(max_concurrent_cycles=2)

    def test_zero_rounds_rejected(self):
        with pytest.raises(ValueError):
            ExperimentConfig(max_rounds=0)