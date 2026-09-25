"""Explicit C08 classification for alternate execution seams."""

from __future__ import annotations

_C08_CLASSIFICATIONS = {
    "decision_orchestrator": "legacy_noncanonical",
    "execution_intent_handler": "canonical_ingress",
    "pilot": "isolated_human",
    "experiment": "isolated_experimental",
    "trade_service": "legacy_noncanonical",
    "research_advisory": "paper_only",
    "production_simulation": "simulation_only",
    "bootstrap_measurement": "measurement_scope",
    "backtest": "offline_only",
    "emergency_close": "emergency_protection",
    "native_fallback": "emergency_protection",
    "direct_binance_ops": "operational_drill",
}


def classify_c08_path(path: str) -> str:
    """Return the governed class for a known C08 execution seam."""

    try:
        return _C08_CLASSIFICATIONS[path.strip().lower()]
    except KeyError as exc:
        raise ValueError(f"unknown C08 execution path: {path!r}") from exc
