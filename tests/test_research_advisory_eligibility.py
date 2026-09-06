"""Task 3: advisory eligibility (empty source set) + paper-only defaults."""

from __future__ import annotations

from sigforge.research_advisory.eligibility import (
    ADVISORY_ELIGIBLE_ARTIFACTS,
    is_advisory_eligible,
    load_advisory_defaults,
)


def test_initial_source_set_is_empty():
    assert ADVISORY_ELIGIBLE_ARTIFACTS == frozenset()
    assert is_advisory_eligible("anything") is False


def test_hbbo_discovery_unit_not_eligible():
    assert is_advisory_eligible("H-BBO-CD-BTCUSDT-H6-discovery-artifact") is False


def test_defaults_are_paper_first_and_capped():
    cfg = load_advisory_defaults()
    assert cfg["mode"] == "paper"
    assert cfg["enabled_modes"] == ["paper"]
    assert cfg["demo"] is False
    assert cfg["testnet"] is False
    assert cfg["leverage"] == 1
    assert cfg["symbol_allowlist"] == ["BTCUSDT"]
    assert cfg["notional_cap_usdt"] == 60
    assert cfg["freshness_window_s"] == 1800
    assert cfg["eligible_artifacts"] == []
