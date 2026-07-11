from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class WorkflowContext:
    symbol: str = "BTC/USDT"
    timeframe: str = "1h"
    trace_id: str = ""
    dry_run: bool = False
    app: Any = None
    snapshot: Any = None
    forecast: Any = None
    scenario: Any = None
    research: Any = None
    decision_state: Any = None
    intent: Any = None
    gate_result: Any = None
    bridge_ref: Any = None
    stop_requested: bool = False
    node_results: dict[str, Any] = field(default_factory=dict)
    extras: dict[str, Any] = field(default_factory=dict)
