from __future__ import annotations

from datetime import datetime, timezone

import numpy as np

from .policy import DiscountedLinUCB


def is_voided(ledger, trace_id: str) -> bool:
    """True when a bandit_reward_void event exists for the trace."""
    return any(
        rec["trace_id"] == trace_id
        for rec in ledger.by_kind("bandit_reward_void")
    )


def has_applied_settlement(ledger, trace_id: str) -> bool:
    """True when an applied (weight-changing) bandit_settled exists for the trace."""
    return any(
        rec["trace_id"] == trace_id
        and isinstance(rec["payload"], dict)
        and rec["payload"].get("applied") is True
        for rec in ledger.by_kind("bandit_settled")
    )


def void_reward(ledger, *, trace_id: str, reason: str = "") -> bool:
    """Append a bandit_reward_void event; idempotent no-op when already voided.

    Returns True when a new void event was written, False on duplicate.
    Never deletes or overwrites existing ledger history.
    """
    if is_voided(ledger, trace_id):
        return False
    ledger.append(
        trace_id=trace_id,
        symbol="",
        kind="bandit_reward_void",
        payload={
            "trace_id": trace_id,
            "reason": reason,
            "created_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    return True


def _fresh_state(live: dict) -> dict:
    arms = list(live.get("arms", []))
    dim = int(live.get("dim", 0))
    fresh = dict(live)
    fresh["A"] = {arm: np.eye(dim).tolist() for arm in arms}
    fresh["b"] = {arm: [0.0] * dim for arm in arms}
    return fresh


def rebuild_policy_from_ledger(ledger, *, policy: DiscountedLinUCB) -> dict:
    """Rebuild the bandit policy state dict from ledger (B5 I6).

    Base = latest bandit_state checkpoint that precedes the earliest voided
    applied settlement; with nothing voided the latest checkpoint is the base.
    When no clean checkpoint exists, a fresh zero state is the base
    (ledger-as-truth). Applied settlements after the base are replayed unless
    their trace is voided; only settlements carrying a context snapshot
    (outcome-wiring path) can be delta-replayed, others are skipped.

    `policy` must be a DiscountedLinUCB-like instance (from_state available)
    used only as a template for arms/dim. The passed policy is NOT mutated;
    the rebuilt state dict is returned for the caller to apply via
    DiscountedLinUCB.from_state(...).
    """
    settle_recs = ledger.by_kind("bandit_settled")
    state_recs = ledger.by_kind("bandit_state")
    voided = {rec["trace_id"] for rec in ledger.by_kind("bandit_reward_void")}

    applied = [
        rec for rec in settle_recs
        if isinstance(rec["payload"], dict) and rec["payload"].get("applied") is True
    ]
    earliest_voided_id = min(
        (rec["id"] for rec in applied if rec["trace_id"] in voided),
        default=None,
    )

    base_state: dict | None = None
    base_id = 0
    for rec in state_recs:
        if earliest_voided_id is None or rec["id"] < earliest_voided_id:
            base_state = rec["payload"]
            base_id = rec["id"]

    if base_state is not None and isinstance(base_state, dict):
        scratch = policy.from_state(base_state)
    else:
        scratch = policy.from_state(_fresh_state(policy.to_state()))

    for rec in applied:
        if rec["id"] <= base_id:
            continue
        if rec["trace_id"] in voided:
            continue
        payload = rec["payload"]
        arm = payload.get("arm")
        context = payload.get("context")
        reward = payload.get("reward")
        if arm is None or context is None or reward is None:
            continue
        scratch.update(arm, np.array(context, dtype=float), float(reward))
    return scratch.to_state()
