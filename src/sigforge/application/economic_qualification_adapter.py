"""M02 compat adapter: READ OLD -> MAP -> MARK LEGACY -> EXPOSE."""
from __future__ import annotations
from typing import Any
from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_MIN_EDGE_BPS
COMPAT_MARK = "M02-COMPAT-READ"
def certification_numbers_to_economic_inputs(numbers: dict[str, Any]) -> dict[str, Any]:
    return {
        "net_edge_bps": (numbers or {}).get("net_edge_bps"),
        "net_ci_low_bps": (numbers or {}).get("net_ci_low_bps"),
        "net_ci_high_bps": (numbers or {}).get("net_ci_high_bps"),
        "hurdle_ref": "PRODUCTION_MIN_EDGE_BPS",
        "hurdle_bps": float(PRODUCTION_MIN_EDGE_BPS),
        "compatibility": COMPAT_MARK,
    }
def authority_may_consume(*, economic_qualified_verdict: str, certification_decision: str) -> bool:
    """M02-U5 boundary predicate only: consume, never recompute 22/net."""
    return economic_qualified_verdict == "PASS" and certification_decision == "CERTIFIED"
