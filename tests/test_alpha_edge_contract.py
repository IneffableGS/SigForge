from __future__ import annotations

from sigforge.layer7_evolution.alpha.edge_contract import (
    ProductionEdge,
    resolve_production_edge,
)
from sigforge.application.decision_pipeline import run_alpha_gate
from sigforge.core.config.settings import AlphaSettings
from sigforge.layer7_evolution.alpha.gate import AlphaGate
from types import SimpleNamespace


def _authority_edge(value: float | None) -> ProductionEdge | None:
    if value is None:
        return None
    return ProductionEdge(
        direction="long",
        edge_bps=value,
        provenance={"source": "alpha_authority"},
    )


def test_missing_authority_edge_is_none_in_live():
    result = resolve_production_edge(
        mode="live",
        authority_edge=None,
        heuristic_direction=0.9,
        heuristic_confidence=0.9,
    )
    assert result is None


def test_live_uses_authority_edge_not_heuristic():
    result = resolve_production_edge(
        mode="live",
        authority_edge=_authority_edge(12.5),
        heuristic_direction=0.51,
        heuristic_confidence=0.95,
    )
    assert result is not None
    assert result.edge_bps == 12.5


def test_non_live_keeps_legacy_edge_surface():
    # The new contract should only remove heuristic fallback in live mode.
    # Paper/research still gets the old advisory path through gate.py.
    result = resolve_production_edge(
        mode="paper",
        authority_edge=None,
        heuristic_direction=0.6,
        heuristic_confidence=0.55,
    )
    assert result is None


def test_run_alpha_gate_live_missing_authority_is_blocked():
    gate = AlphaGate(AlphaSettings(enabled=True, min_edge_bps=8.0))
    app = SimpleNamespace(mode="live", alpha_gate=gate, settings=None)
    forecast = SimpleNamespace(
        direction_prob=0.9,
        confidence=0.9,
        forecast_return=0.01,
        quantiles={},
        trend="up",
    )
    result = run_alpha_gate(
        app,
        "SOL/USDT",
        forecast,
        {"regime": "ranging", "decision": SimpleNamespace(action="open_long")},
    )
    assert result.allowed is False
    assert result.reason != "no_alpha_gate"
