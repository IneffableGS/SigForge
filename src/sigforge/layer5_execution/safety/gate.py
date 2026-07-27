"""Trading Safety Gate — unified open-permission control (Phase 2B-2).

Fail-closed: Truth Verified ∧ Safety NORMAL ∧ Kill inactive ∧ no Emergency.
Does not modify Execution Truth. CLOSE/REDUCE are not blocked by this gate.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.contracts.trading_context import TradingContext, TradingMode
from sigforge.layer5_execution.safety.state import SafetyState
from sigforge.layer5_execution.safety.store import load_safety_snapshot

if TYPE_CHECKING:
    from sigforge.persistence.repository import Repository

_OPENS_NEW_RISK = (
    IntentType.OPEN_LONG,
    IntentType.OPEN_SHORT,
    IntentType.ADD,
    IntentType.REVERSE,
)

_HARD_MODES = frozenset({TradingMode.TESTNET, TradingMode.LIVE})

_GATE_AUDIT_KEY = "safety_gate_audit"
_AUDIT_CAP = 200


@dataclass(frozen=True, slots=True)
class GateDecision:
    allowed: bool
    reasons: tuple[str, ...] = ()
    result: str = "ALLOW"  # ALLOW | DENY
    safety_state: str = ""
    truth_state: str = ""
    audit: dict[str, Any] | None = None

    @property
    def denied(self) -> bool:
        return not self.allowed


@dataclass
class TradingSafetyGate:
    """Pre-trade / open-order permission gate."""

    repository: Repository

    def evaluate(
        self,
        intent: TradeIntent,
        *,
        trading_context: TradingContext | None = None,
    ) -> GateDecision:
        if intent.intent_type not in _OPENS_NEW_RISK:
            return GateDecision(allowed=True, result="ALLOW", reasons=())

        hard = trading_context is None or trading_context.mode in _HARD_MODES
        reasons: list[str] = []
        safety_label = "unknown"
        truth_label = "unknown"

        # --- Safety state (fail closed on missing / load issues) ---
        try:
            raw = self.repository.load_safety_state()
        except Exception as exc:  # noqa: BLE001 — fail closed
            reasons.append(f"[SAFETY_GATE] persistence_failure: {exc}")
            return self._deny(
                reasons,
                safety_state="unknown",
                truth_state=truth_label,
                action="open",
            )

        if raw is None:
            if hard:
                reasons.append(
                    "[SAFETY_GATE] safety_state_missing: refuse open until Safety NORMAL persisted"
                )
            # paper soft: treat missing as NORMAL for safety plane only
            safety_label = "missing"
        else:
            try:
                snap = load_safety_snapshot(self.repository)
                assert snap is not None
                safety_label = snap.state.value
                if snap.state != SafetyState.NORMAL:
                    reasons.append(
                        f"[SAFETY_GATE] safety_state={snap.state.value} "
                        f"(require NORMAL)"
                    )
                if snap.kill_switch or snap.effective_kill_switch():
                    if snap.state != SafetyState.NORMAL:
                        pass  # already covered
                    elif snap.kill_switch:
                        reasons.append("[SAFETY_GATE] kill_switch active in safety_state")
                if snap.state == SafetyState.EMERGENCY:
                    reasons.append("[SAFETY_GATE] emergency block active")
            except Exception as exc:  # noqa: BLE001
                reasons.append(f"[SAFETY_GATE] safety_state_corrupt: {exc}")
                return self._deny(
                    reasons,
                    safety_state="corrupt",
                    truth_state=truth_label,
                    action="open",
                )

        # --- Context kill / emergency (even if store says NORMAL) ---
        if trading_context is not None:
            if trading_context.kill_switch:
                reasons.append("[SAFETY_GATE] kill_switch active on TradingContext")
            from sigforge.contracts.trading_state import TradingState as TS

            if trading_context.trading_state != TS.NORMAL:
                reasons.append(
                    f"[SAFETY_GATE] trading_context.state="
                    f"{trading_context.trading_state.value}"
                )

        # --- Execution Truth (hard modes always; paper soft) ---
        if hard:
            try:
                truth = self.repository.load_execution_truth_state()
            except Exception as exc:  # noqa: BLE001
                reasons.append(f"[SAFETY_GATE] truth_persistence_failure: {exc}")
                return self._deny(
                    reasons,
                    safety_state=safety_label,
                    truth_state="error",
                    action="open",
                )
            if truth is None:
                truth_label = "missing"
                reasons.append(
                    "[SAFETY_GATE] truth_unverified: execution truth state missing"
                )
            else:
                verified = truth.get("truth_verified") is True
                truth_label = "verified" if verified else "unverified"
                if not verified:
                    recovery = truth.get("recovery_state") or "unknown"
                    reasons.append(
                        f"[SAFETY_GATE] truth_unverified: "
                        f"truth_verified=false (recovery_state={recovery})"
                    )
        else:
            truth_label = "paper_soft"

        if reasons:
            # de-dupe while preserving order
            uniq: list[str] = []
            for r in reasons:
                if r not in uniq:
                    uniq.append(r)
            return self._deny(
                uniq,
                safety_state=safety_label,
                truth_state=truth_label,
                action="open",
            )

        return GateDecision(
            allowed=True,
            result="ALLOW",
            reasons=(),
            safety_state=safety_label or SafetyState.NORMAL.value,
            truth_state=truth_label,
        )

    def list_deny_audits(self) -> list[dict[str, Any]]:
        raw = self.repository.get_state(_GATE_AUDIT_KEY, "")
        if not raw:
            return []
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return []
        return data if isinstance(data, list) else []

    def _deny(
        self,
        reasons: list[str],
        *,
        safety_state: str,
        truth_state: str,
        action: str,
    ) -> GateDecision:
        audit = {
            "event_id": str(uuid4()),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": action,
            "reason": "; ".join(reasons),
            "reasons": list(reasons),
            "safety_state": safety_state,
            "truth_state": truth_state,
            "result": "DENY",
        }
        self._append_audit(audit)
        return GateDecision(
            allowed=False,
            result="DENY",
            reasons=tuple(reasons),
            safety_state=safety_state,
            truth_state=truth_state,
            audit=audit,
        )

    def _append_audit(self, event: dict[str, Any]) -> None:
        events = self.list_deny_audits()
        events.append(event)
        if len(events) > _AUDIT_CAP:
            events = events[-_AUDIT_CAP:]
        self.repository.set_state(_GATE_AUDIT_KEY, json.dumps(events))
