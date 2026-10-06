"""M03 canonical ExecutionFeasible (Human Gate APPROVED shape).

Pre-trade execution-feasibility verdict only. Never execution truth, never
economic truth, never research truth. UNKNOWN (missing input) is never
coerced to FAIL/FALSE/0/PASS/estimate. REALIZED provenance is rejected:
realized execution facts belong to ExecutionTruth, never to pre-trade
feasibility truth.
"""
from __future__ import annotations
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, field_validator
from sigforge.contracts.canonical_serialization import (
    canonical_identifier,
    coerce,
    fingerprint,
)
FINGERPRINT_TARGET: Literal["execution_feasible_v1"] = "execution_feasible_v1"
FEASIBILITY_VERSION_DEFAULT = "feasibility-v1"
VERDICTS = ("PASS", "FAIL", "UNKNOWN", "INSUFFICIENT")
FEASIBILITY_STATES = ("PASS", "FAIL", "UNKNOWN", "INSUFFICIENT")
INPUT_STATES = ("PASS", "FAIL", "UNKNOWN")
PROVENANCES = ("MEASURED", "MODELED", "CONSERVATIVE", "UNKNOWN")
FORBIDDEN_PROVENANCE = ("REALIZED", "EXECUTION_TRUTH", "ACCOUNTING_TRUTH")
MARKET_TYPES = ("spot", "futures")
SIDES = ("long", "short", "both")
_STATE_FIELDS = ("liquidity_state", "venue_state", "latency_state", "market_condition_state")
REASON_UNKNOWN_INPUT = "FEASIBILITY_UNKNOWN_INPUT"
REASON_INSUFFICIENT = "FEASIBILITY_INSUFFICIENT_EVIDENCE"
REASON_STATE_FAIL = "FEASIBILITY_STATE_FAIL"


class ExecutionFeasible(BaseModel):
    model_config = ConfigDict(frozen=True)
    execution_feasibility_id: str
    execution_feasibility_version: str = FEASIBILITY_VERSION_DEFAULT
    venue: str
    symbol: str
    market_type: str = "futures"
    side: str = "long"
    order_type: str = "UNKNOWN"
    size_ref: str = ""
    price_context: str = ""
    liquidity_state: str = "UNKNOWN"
    venue_state: str = "UNKNOWN"
    latency_state: str = "UNKNOWN"
    market_condition_state: str = "UNKNOWN"
    cost_readiness_ref: str = ""
    scenario_id: str = "base"
    validation_scope: str = ""
    provenance: str = "UNKNOWN"
    policy_ref: str = ""
    policy_version: str = ""
    hurdle_refs: tuple[str, ...] = ()
    evidence_refs: tuple[str, ...] = ()
    verdict: str = "UNKNOWN"
    reason_codes: tuple[str, ...] = ()

    @field_validator(
        "execution_feasibility_id",
        "execution_feasibility_version",
        "venue",
        "symbol",
        "scenario_id",
        mode="before",
    )
    @classmethod
    def _ids(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="execution_feasible")

    @field_validator("market_type", mode="before")
    @classmethod
    def _market(cls, value: Any) -> str:
        text = str(value).strip().lower()
        if text not in MARKET_TYPES:
            raise ValueError(f"market_type must be one of {MARKET_TYPES}")
        return text

    @field_validator("side", mode="before")
    @classmethod
    def _side(cls, value: Any) -> str:
        text = str(value).strip().lower()
        if text not in SIDES:
            raise ValueError(f"side must be one of {SIDES}")
        return text

    @field_validator(*_STATE_FIELDS, mode="before")
    @classmethod
    def _state(cls, value: Any) -> str:
        text = str(value).strip().upper()
        if text not in INPUT_STATES:
            raise ValueError(f"feasibility input state must be one of {INPUT_STATES}")
        return text

    @field_validator("provenance", mode="before")
    @classmethod
    def _provenance(cls, value: Any) -> str:
        text = str(value).strip().upper()
        if text in FORBIDDEN_PROVENANCE:
            raise ValueError(
                "REALIZED provenance belongs to ExecutionTruth, never to pre-trade ExecutionFeasible"
            )
        if text not in PROVENANCES:
            raise ValueError(f"provenance must be one of {PROVENANCES}")
        return text

    @field_validator("verdict", mode="before")
    @classmethod
    def _verdict(cls, value: Any) -> str:
        text = str(value).strip().upper()
        if text not in VERDICTS:
            raise ValueError(f"verdict must be one of {VERDICTS}")
        return text

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "fingerprint_target": FINGERPRINT_TARGET,
            "execution_feasibility_version": self.execution_feasibility_version,
            "venue": self.venue,
            "symbol": self.symbol,
            "market_type": self.market_type,
            "side": self.side,
            "order_type": self.order_type,
            "size_ref": self.size_ref,
            "scenario_id": self.scenario_id,
            "validation_scope": self.validation_scope,
            "states": {name: getattr(self, name) for name in _STATE_FIELDS},
            "provenance": self.provenance,
            "policy_ref": self.policy_ref,
            "evidence_refs": sorted(self.evidence_refs),
        }

    @property
    def execution_feasibility_fingerprint(self) -> str:
        return fingerprint(self.canonical_payload())

    @classmethod
    def derive(cls, **kwargs: Any) -> "ExecutionFeasible":
        states = [str(kwargs.get(name, "UNKNOWN")).strip().upper() for name in _STATE_FIELDS]
        evidence = tuple(kwargs.get("evidence_refs", ()) or ())
        scope = str(kwargs.get("validation_scope", "") or "").strip()
        scenario = str(kwargs.get("scenario_id", "") or "").strip()
        if not evidence or not scope or not scenario:
            verdict, reasons = "INSUFFICIENT", (REASON_INSUFFICIENT,)
        elif any(state == "UNKNOWN" for state in states):
            verdict, reasons = "UNKNOWN", (REASON_UNKNOWN_INPUT,)
        elif any(state == "FAIL" for state in states):
            failed = sorted(name for name in _STATE_FIELDS if str(kwargs.get(name, "")).strip().upper() == "FAIL")
            verdict, reasons = "FAIL", tuple(f"{REASON_STATE_FAIL}:{name}" for name in failed)
        else:
            verdict, reasons = "PASS", ()
        return cls(verdict=verdict, reason_codes=reasons, **kwargs)

