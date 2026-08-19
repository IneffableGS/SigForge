"""Wave K Phase 1 - Production Alpha Decision Authority (pure function seam).

Evaluates whether a governed alpha signal may influence the decision path.
Explicit ENHANCE mode only; pure and stateless. Consumes resolver / H1 / H2 /
H3 / H4 outputs (passed in) and NEVER writes any state, registry or ledger.

States:
  NO_ALPHA                   - no mode / no eligible signals
  SHADOW                     - advisory only (mode != enhance, or not live)
  ELIGIBLE                   - enhance + all conditions green, approval not
                                yet assessed
  ENHANCE_PENDING_APPROVAL   - eligible but awaiting human approval
  ENHANCE_ACTIVE             - approved: may influence the decision path
  BLOCKED                    - any fail-closed condition (incl. edge=None)

Fail-closed invariant: ``expected_edge_bps=None`` (or non-finite / non-positive)
BLOCKS. Research proxies (IC / confidence / factor score / win rate /
correlation) are NEVER used to derive an edge.
"""

from __future__ import annotations

import enum
import math
from dataclasses import dataclass
from typing import Any, Literal

from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_MIN_EDGE_BPS


class AlphaAuthorityState(str, enum.Enum):
    NO_ALPHA = "no_alpha"
    SHADOW = "shadow"
    ELIGIBLE = "eligible"
    ENHANCE_PENDING_APPROVAL = "enhance_pending_approval"
    ENHANCE_ACTIVE = "enhance_active"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class AlphaAuthorityDecision:
    """Read-only verdict of the authority evaluation (no side effects)."""

    state: AlphaAuthorityState
    allowed: bool
    alpha_ref: str | None
    mode: str
    edge_bps: float | None
    reasons: tuple[str, ...] = ()
    # P0-B audit evidence: raw approval input and its provenance. "absent"
    # means approval was never consulted (no eligible signal / registry
    # missing or unreadable); the runtime seam stamps these before any
    # consumer persists the decision.
    human_approved: bool | None = None
    approval_source: str = "absent"

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state.value,
            "allowed": self.allowed,
            "alpha_ref": self.alpha_ref,
            "mode": self.mode,
            "edge_bps": self.edge_bps,
            "reasons": list(self.reasons),
            "human_approved": self.human_approved,
            "approval_source": self.approval_source,
        }


def _valid_edge(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if not isinstance(value, (int, float)):
        return False
    return math.isfinite(float(value)) and float(value) > 0.0


def authority_edge_bps(
    decision: AlphaAuthorityDecision | None,
) -> float | None:
    """Return the gate-consumable edge for an ENHANCE_ACTIVE authority.

    None for every other state, for ``allowed=False``, or for a missing /
    non-finite / non-positive edge (fail-closed). Never derives an edge.
    """
    if decision is None:
        return None
    if decision.state is not AlphaAuthorityState.ENHANCE_ACTIVE:
        return None
    if not decision.allowed:
        return None
    if not _valid_edge(decision.edge_bps):
        return None
    return float(decision.edge_bps)


def authority_audit_metadata(
    decision: AlphaAuthorityDecision,
) -> dict[str, Any]:
    """Read-only audit metadata for an authority decision (no side effects)."""
    return {
        "state": decision.state.value,
        "alpha_ref": decision.alpha_ref,
        "edge_bps": decision.edge_bps,
        "integration_mode": decision.mode,
        "approved": decision.allowed,
        "reasons": list(decision.reasons),
        "human_approved": decision.human_approved,
        "approval_source": decision.approval_source,
    }


def bind_authority_to_intent(
    intent: Any,
    authority: AlphaAuthorityDecision | None,
) -> Any:
    """Additively bind ENHANCE_ACTIVE authority metadata onto a TradeIntent.

    Rides on the existing ``strategy_source`` dict so the TRADE_INTENT ledger
    payload carries it without any schema change. Every other state (or None)
    returns the intent unchanged - zero decision impact.
    """
    if authority is None or authority.state is not AlphaAuthorityState.ENHANCE_ACTIVE:
        return intent
    strategy_source = dict(intent.strategy_source or {})
    strategy_source["alpha_authority"] = authority_audit_metadata(authority)
    return intent.model_copy(update={"strategy_source": strategy_source})


def evaluate_alpha_authority(
    *,
    integration_mode: Literal["off", "audit_only", "enhance"] = "audit_only",
    eligible_signals: list[Any] | None = None,
    alpha_ref: str | None = None,
    expected_edge_bps: float | None = None,
    registry_state: str = "",
    health_ok: bool | None = None,
    decay_ok: bool | None = None,
    evidence_ok: bool | None = None,
    symbol_ok: bool | None = None,
    regime_ok: bool | None = None,
    sample_count: int | None = None,
    human_approved: bool | None = None,
    min_samples: int = 10,
    min_edge_bps: float = PRODUCTION_MIN_EDGE_BPS,
) -> AlphaAuthorityDecision:
    """Pure authority verdict. Never writes; never derives an edge."""

    # 1) NO_ALPHA: integration off or no signals at all.
    if integration_mode == "off":
        return AlphaAuthorityDecision(
            state=AlphaAuthorityState.NO_ALPHA,
            allowed=False,
            alpha_ref=alpha_ref,
            mode=integration_mode,
            edge_bps=None,
            reasons=("integration mode off (fail-closed)",),
            human_approved=human_approved,
        )
    if not eligible_signals:
        return AlphaAuthorityDecision(
            state=AlphaAuthorityState.NO_ALPHA,
            allowed=False,
            alpha_ref=alpha_ref,
            mode=integration_mode,
            edge_bps=None,
            reasons=("no eligible alpha signals (fail-closed)",),
            human_approved=human_approved,
        )

    # 2) SHADOW: advisory only when the integration mode is not enhance.
    if integration_mode != "enhance":
        return AlphaAuthorityDecision(
            state=AlphaAuthorityState.SHADOW,
            allowed=False,
            alpha_ref=alpha_ref,
            mode=integration_mode,
            edge_bps=None,
            reasons=(f"integration mode {integration_mode}: advisory only",),
            human_approved=human_approved,
        )

    # 3) SHADOW: decision authority requires a human-promoted live state (H4).
    if registry_state != "live":
        return AlphaAuthorityDecision(
            state=AlphaAuthorityState.SHADOW,
            allowed=False,
            alpha_ref=alpha_ref,
            mode=integration_mode,
            edge_bps=None,
            reasons=(f"registry state {registry_state or 'unknown'} not live: "
                     "advisory only",),
            human_approved=human_approved,
        )

    # 4) BLOCKED: every fail-closed condition is evaluated; any failure blocks.
    failures: list[str] = []
    if not alpha_ref:
        failures.append("alpha_ref missing (fail-closed)")

    if not _valid_edge(expected_edge_bps):
        failures.append(
            "expected_edge_bps missing or invalid (fail-closed; never derived "
            "from IC/confidence/factor score/win rate)"
        )
        edge_bps: float | None = None
    else:
        edge_bps = float(expected_edge_bps)
        if edge_bps < min_edge_bps:
            failures.append(
                f"expected_edge_bps {edge_bps:.2f} below min_edge_bps "
                f"{min_edge_bps:.2f}"
            )

    if health_ok is not True:
        failures.append("health not ok (fail-closed)")
    if decay_ok is not True:
        failures.append("decay breach or unknown (fail-closed)")
    if evidence_ok is not True:
        failures.append("evidence missing (fail-closed)")
    if symbol_ok is not True:
        failures.append("symbol mismatch (fail-closed)")
    if regime_ok is not True:
        failures.append("regime mismatch (fail-closed)")
    if sample_count is None or sample_count < min_samples:
        failures.append(
            f"insufficient evidence samples: "
            f"{sample_count if sample_count is not None else 'unknown'} < "
            f"{min_samples} (fail-closed)"
        )

    if failures:
        return AlphaAuthorityDecision(
            state=AlphaAuthorityState.BLOCKED,
            allowed=False,
            alpha_ref=alpha_ref,
            mode=integration_mode,
            edge_bps=edge_bps,
            reasons=tuple(failures),
            human_approved=human_approved,
        )

    # 5) All hard conditions green: approval decides the terminal state.
    if human_approved is True:
        state = AlphaAuthorityState.ENHANCE_ACTIVE
        allowed = True
        reasons: tuple[str, ...] = ()
    elif human_approved is False:
        state = AlphaAuthorityState.ENHANCE_PENDING_APPROVAL
        allowed = False
        reasons = ("awaiting human approval (fail-closed)",)
    else:
        state = AlphaAuthorityState.ELIGIBLE
        allowed = False
        reasons = ("approval not assessed (fail-closed)",)

    return AlphaAuthorityDecision(
        state=state,
        allowed=allowed,
        alpha_ref=alpha_ref,
        mode=integration_mode,
        edge_bps=edge_bps,
        reasons=reasons,
        human_approved=human_approved,
    )
