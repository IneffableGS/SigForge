"""Historical bandit ledger records for replay / query / rollback tests.

The runtime recorder that wrote these records was retired (HG-EVOLVE-1103 D5,
OI-45). Ledgers written before that keep ``bandit_settled`` / ``bandit_state``
records, so the replay, query and rollback paths are still tested against
records of exactly the shape the recorder wrote.
"""
from __future__ import annotations

import numpy as np

from sigforge.layer7_evolution.bandit.arms import ARM_IDS
from sigforge.layer7_evolution.bandit.reward import EvaluationLedgerRewardHook


def seed_outcome(ledger, trace_id: str, return_pct: float, symbol: str = "BTCUSDT") -> None:
    ledger.append(trace_id=trace_id, symbol=symbol, kind="paper_alpha",
                  payload={"return_pct": return_pct, "symbol": symbol})


def write_settlement(ledger, policy, *, trace_id: str, arm: str | None, hypothesis_id: str,
                     return_pct: float, context=(1.0, 0.0), symbol: str = "BTCUSDT") -> dict:
    """Append what the retired ``settle_from_outcome`` appended for a paper_alpha outcome."""
    seed_outcome(ledger, trace_id, return_pct, symbol)
    reward = EvaluationLedgerRewardHook(ledger).reward_from_outcome(trace_id)
    ctx = np.asarray(context, dtype=float)
    payload = {
        "trace_id": trace_id, "hypothesis_id": hypothesis_id, "arm": arm, "reward": reward,
        "context": ctx.tolist(), "context_dim": int(ctx.size), "return_source": "paper_alpha",
    }
    if arm is None or arm not in ARM_IDS:
        ledger.append(trace_id=trace_id, symbol=symbol, kind="bandit_settled",
                      payload={**payload, "applied": False, "skip_reason": "unattributed_arm"})
        return {"arm": None, "reward": reward, "applied": False}
    policy.update(arm, ctx, reward)
    ledger.append(trace_id=trace_id, symbol=symbol, kind="bandit_settled",
                  payload={**payload, "applied": True})
    ledger.append(trace_id=trace_id, symbol=symbol, kind="bandit_state", payload=policy.to_state())
    return {"arm": arm, "reward": reward, "applied": True}
