from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from sigforge.contracts.intent import TradeIntent


def export_freqtrade_signals(
    *,
    symbol: str,
    trace_id: str,
    intent: TradeIntent | None,
    decision_action: str,
    regime: str,
    forecast_trend: str | None = None,
    direction_prob: float | None = None,
) -> dict:
    """Export SigForge decision as Freqtrade-compatible signal JSON (comparison only)."""
    side = "long"
    if intent and intent.intent_type.value in {"open_short"}:
        side = "short"
    elif decision_action in {"open_short", "close", "reduce"}:
        side = "short"
    elif decision_action in {"hold"}:
        side = "neutral"

    return {
        "format": "sigforge-freqtrade-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "trace_id": trace_id,
        "pair": symbol.replace("/", ""),
        "symbol": symbol,
        "regime": regime,
        "side": side,
        "decision_action": decision_action,
        "intent_type": intent.intent_type.value if intent else None,
        "confidence": intent.confidence if intent else None,
        "forecast_trend": forecast_trend,
        "direction_prob": direction_prob,
        "agent_votes": intent.agent_votes if intent else {},
        "note": "Comparison export only — not executed by Freqtrade automatically",
    }


def write_freqtrade_export(path: str | Path, payload: dict) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out
