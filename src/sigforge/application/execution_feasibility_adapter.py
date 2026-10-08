"""M03 compat adapter: ExecutionFeasible -> Candidate flags (COMPAT ONLY)."""
from __future__ import annotations
from typing import Any
COMPAT_MARK = "M03-COMPAT-READ"


def feasibility_to_candidate_flags(feasibility: Any) -> dict[str, bool]:
    """Project canonical feasibility states onto legacy booleans (fail-closed).

    UNKNOWN/FAIL/INSUFFICIENT all project to False at the boolean layer; the
    canonical verdict distinction is preserved on ExecutionFeasible itself and
    is never rewritten. risk/safety/HITL are NOT projected here (out of M03).
    """
    return {
        "liquidity_available": str(getattr(feasibility, "liquidity_state", "UNKNOWN")) == "PASS",
        "venue_feasible": str(getattr(feasibility, "venue_state", "UNKNOWN")) == "PASS",
    }


def feasibility_compat_mark() -> str:
    return COMPAT_MARK


EF_PRODUCER_MARK = "M16-EF-PRODUCER-V1"
EF_PROVENANCES = ("MEASURED", "MODELED", "CONSERVATIVE", "UNKNOWN")
EF_FORBIDDEN_SOURCES = ("REALIZED", "EXECUTION_TRUTH", "ACCOUNTING_TRUTH", "ECONOMIC_SAMPLE")


def _norm_state(value: object) -> str:
    text = str(value or "UNKNOWN").strip().upper()
    return text if text in ("PASS", "FAIL", "UNKNOWN") else "UNKNOWN"


def produce_execution_feasible(*, venue: str = "", symbol: str = "", market_type: str = "futures", side: str = "long", order_type: str = "UNKNOWN", size_ref: str = "", price_context: str = "", liquidity_state: object = None, venue_state: object = None, latency_state: object = None, market_condition_state: object = None, scenario_id: str = "base", validation_scope: str = "", provenance: str = "UNKNOWN", policy_ref: str = "", policy_version: str = "", evidence_refs: tuple = (), execution_feasibility_id: str = "", source_kind: str = "") -> object:
    """M16 canonical EF production producer (production-safe, fail-closed).

    Never consumes ExecutionTruth / realized fills / EconomicSample. A caller
    passing a realized source kind is rejected with ValueError (never coerced
    to UNKNOWN inside the truth contract).
    """
    from sigforge.contracts.execution_feasible import ExecutionFeasible

    if str(source_kind or "").strip().upper() in EF_FORBIDDEN_SOURCES:
        raise ValueError(f"EF_FORBIDDEN_SOURCE:{source_kind}")
    prov = str(provenance or "UNKNOWN").strip().upper()
    if prov not in EF_PROVENANCES:
        raise ValueError(f"EF_PROVENANCE_INVALID:{provenance}")
    states = {
        "liquidity_state": _norm_state(liquidity_state),
        "venue_state": _norm_state(venue_state),
        "latency_state": _norm_state(latency_state),
        "market_condition_state": _norm_state(market_condition_state),
    }
    feasibility_id = str(execution_feasibility_id or f"{venue}-{symbol}-{side}-{scenario_id}").strip() or "ef-unknown"
    return ExecutionFeasible.derive(
        execution_feasibility_id=feasibility_id,
        venue=venue or "UNKNOWN",
        symbol=symbol or "UNKNOWN",
        market_type=market_type,
        side=side,
        order_type=order_type or "UNKNOWN",
        size_ref=size_ref or "",
        price_context=price_context or "",
        scenario_id=scenario_id or "base",
        validation_scope=validation_scope or "",
        provenance=prov,
        policy_ref=policy_ref or "",
        policy_version=policy_version or "",
        evidence_refs=tuple(evidence_refs or ()),
        **states,
    )


def ef_producer_mark() -> str:
    return EF_PRODUCER_MARK
