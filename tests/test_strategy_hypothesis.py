from __future__ import annotations

import pytest

from sigforge.layer7_evolution.research.strategy_hypothesis import (
    StrategyHypothesis,
    StrategyHypothesisRegistry,
)


def _hypothesis(**overrides) -> StrategyHypothesis:
    kwargs = {
        "hypothesis_id": "MOM-1",
        "market": "crypto_perp",
        "symbol_scope": ("SOL/USDT",),
        "direction_scope": "both",
        "feature_set": "ohlcv",
        "label_definition": "close-to-close forward return",
        "prediction_horizon": 12,
        "intended_holding_period": 12,
        "entry_rule": "momentum sign",
        "exit_rule": "fixed horizon",
        "expected_edge_definition": "mean net bps per trade",
        "cost_model_version": "canonical-v1",
        "regime_scope": ("all",),
        "evidence_version": "",
        "model_version": "",
        "feature_version": "",
        "research_window": "2020-09-14/2026-08-16",
        "validation_protocol": "purged-walk-forward",
        "economic_rationale": "trend persistence",
    }
    kwargs.update(overrides)
    return StrategyHypothesis(**kwargs)


def test_valid_hypothesis_passes_validation() -> None:
    ok, reasons = _hypothesis().validate()
    assert ok is True, reasons


def test_horizon_mismatch_is_rejected() -> None:
    ok, reasons = _hypothesis(intended_holding_period=24).validate()
    assert ok is False
    assert "HORIZON_MISMATCH" in reasons


def test_missing_economic_rationale_is_rejected() -> None:
    ok, reasons = _hypothesis(economic_rationale="").validate()
    assert ok is False
    assert "MISSING_ECONOMIC_RATIONALE" in reasons


def test_invalid_direction_scope_is_rejected() -> None:
    ok, reasons = _hypothesis(direction_scope="sideways").validate()
    assert ok is False
    assert "INVALID_DIRECTION_SCOPE" in reasons


def test_scope_matching_is_strict() -> None:
    h = _hypothesis()
    assert h.scope_matches(symbol="SOL/USDT", horizon=12, regime="all", direction="long") is True
    assert h.scope_matches(symbol="BTC/USDT", horizon=12, regime="all", direction="long") is False
    assert h.scope_matches(symbol="SOL/USDT", horizon=24, regime="all", direction="long") is False


def test_direction_scope_enforced() -> None:
    long_only = _hypothesis(direction_scope="long")
    assert long_only.scope_matches(symbol="SOL/USDT", horizon=12, regime="all", direction="short") is False


def test_registry_rejects_invalid_and_duplicate() -> None:
    registry = StrategyHypothesisRegistry()
    registry.register(_hypothesis())
    with pytest.raises(ValueError, match="duplicate"):
        registry.register(_hypothesis())
    with pytest.raises(ValueError, match="invalid"):
        registry.register(_hypothesis(economic_rationale=""))


def test_registry_lookup() -> None:
    registry = StrategyHypothesisRegistry()
    registry.register(_hypothesis())
    assert registry.get("MOM-1") is not None
    assert registry.get("missing") is None
    assert len(registry.all()) == 1
