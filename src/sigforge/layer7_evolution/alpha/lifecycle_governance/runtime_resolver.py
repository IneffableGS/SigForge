"""Wave I P1: Alpha Runtime Resolver (governance filtering only).

Decides WHICH candidate alpha_refs may enter runtime (state/health/decay/
evidence eligibility) and returns the AlphaSignalInput provided by an injected
production-chain provider. It NEVER generates or invents signals; a missing
provider result is a fail-closed rejection. Reuses H2 health state and H3
decay breach semantics without re-implementing them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class LiveEligibility:
    eligible: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {"eligible": self.eligible, "reasons": list(self.reasons)}


def is_live_eligible(
    alpha_ref: str,
    *,
    state: str,
    health: Any,
    decay: Any,
    evidence_present: bool,
) -> LiveEligibility:
    """Pure live eligibility: state=live + healthy + no breach + evidence."""
    reasons: list[str] = []
    if state != "live":
        reasons.append(f"state not live: {state}")
    health_state = getattr(health, "state", "") if health is not None else ""
    if health is None or health_state != "healthy":
        reasons.append("health not healthy")
    if decay is None or getattr(decay, "breach", False):
        reasons.append("decay breach")
    if not evidence_present:
        reasons.append("evidence missing")
    return LiveEligibility(eligible=not reasons, reasons=tuple(reasons))


def alpha_passes_gate(health: Any, decay: Any) -> bool:
    """Thin gate over H2/H3 outputs (no re-implementation)."""
    return (
        health is not None
        and getattr(health, "state", "") == "healthy"
        and decay is not None
        and not getattr(decay, "breach", False)
    )


@dataclass(frozen=True)
class ResolvedAlphaSignals:
    symbol: str
    regime: str
    mode: str
    eligible: tuple[dict[str, Any], ...]
    rejected: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "regime": self.regime,
            "mode": self.mode,
            "eligible": [
                {"alpha_ref": e["alpha_ref"], "signal": e["signal"].to_dict()}
                for e in self.eligible
            ],
            "rejected": [dict(r) for r in self.rejected],
        }


class AlphaRuntimeResolver:
    def __init__(
        self,
        *,
        registry: Any,
        health_provider: Callable[[str], Any],
        decay_provider: Callable[[str], Any],
        signal_provider: Callable[[str], Any | None],
    ) -> None:
        self._registry = registry
        self._health_provider = health_provider
        self._decay_provider = decay_provider
        self._signal_provider = signal_provider

    def resolve(
        self,
        candidate_refs: list[str],
        *,
        symbol: str,
        regime: str,
        mode: str = "live",
    ) -> ResolvedAlphaSignals:
        eligible: list[dict[str, Any]] = []
        rejected: list[dict[str, Any]] = []
        for alpha_ref in candidate_refs:
            state = self._registry.effective_state(alpha_ref)
            allowed_states = ("live",) if mode == "live" else ("shadow", "live")
            if state not in allowed_states:
                rejected.append(
                    {
                        "alpha_ref": alpha_ref,
                        "reasons": [f"state not allowed for {mode}: {state}"],
                    }
                )
                continue
            records = self._registry.history(alpha_ref)
            evidence_present = bool(records and records[-1].evidence_fingerprints)
            if not evidence_present:
                rejected.append(
                    {"alpha_ref": alpha_ref, "reasons": ["evidence missing"]}
                )
                continue
            health = self._health_provider(alpha_ref)
            decay = self._decay_provider(alpha_ref)
            health_ok = health is not None and getattr(health, "state", "") == "healthy"
            decay_ok = decay is not None and not getattr(decay, "breach", False)
            if not (health_ok and decay_ok):
                reasons = []
                if not health_ok:
                    reasons.append("health not healthy")
                if not decay_ok:
                    reasons.append("decay breach")
                rejected.append({"alpha_ref": alpha_ref, "reasons": reasons})
                continue
            signal = self._signal_provider(alpha_ref)
            if signal is None:
                rejected.append(
                    {"alpha_ref": alpha_ref, "reasons": ["no signal from production chain"]}
                )
                continue
            if getattr(signal, "symbol", "") != symbol:
                rejected.append(
                    {
                        "alpha_ref": alpha_ref,
                        "reasons": [f"symbol mismatch: {signal.symbol}"],
                    }
                )
                continue
            eligible.append({"alpha_ref": alpha_ref, "signal": signal})
        return ResolvedAlphaSignals(
            symbol=symbol,
            regime=regime,
            mode=mode,
            eligible=tuple(eligible),
            rejected=tuple(rejected),
        )


def attach_resolved_alpha(
    state: dict[str, Any],
    resolved: ResolvedAlphaSignals,
) -> dict[str, Any]:
    """Attach resolver output to a decision state (advisory; no eligible => no signals)."""
    from sigforge.layer7_evolution.alpha.shadow_comparison import attach_alpha_shadow

    state["alpha_resolved"] = resolved.to_dict()
    signals = [entry["signal"] for entry in resolved.eligible]
    if not signals:
        return state
    state["alpha_signals"] = signals
    attach_alpha_shadow(state, signals)
    return state
