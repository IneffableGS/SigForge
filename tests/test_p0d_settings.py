"""P0-D Step A: decision_fusion_v0 flag default (TDD)."""

from __future__ import annotations

from sigforge.core.config.settings import AnalysisProfileSettings


def test_decision_fusion_v0_default_off() -> None:
    assert AnalysisProfileSettings().decision_fusion_v0 is False


def test_decision_fusion_v0_enableable() -> None:
    profile = AnalysisProfileSettings(decision_fusion_v0=True)
    assert profile.decision_fusion_v0 is True
