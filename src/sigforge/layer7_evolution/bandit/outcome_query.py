from __future__ import annotations


class OutcomeQuery:
    """Read-only aggregation over outcome-wiring ledger kinds (B5 I5).

    Derived only from EvaluationLedger records: bandit_settled /
    bandit_outcome_reward / bandit_reward_void / bandit_state. Zero writes.
    """

    _KINDS = frozenset(
        {
            "bandit_settled",
            "bandit_outcome_reward",
            "bandit_reward_void",
            "bandit_state",
        }
    )

    def __init__(self, ledger) -> None:
        self._ledger = ledger

    @staticmethod
    def _reward_of(payload: dict) -> float:
        try:
            return float(payload.get("reward") or 0.0)
        except (TypeError, ValueError):
            return 0.0

    def _voided_trace_ids(self) -> set[str]:
        return {rec["trace_id"] for rec in self._ledger.by_kind("bandit_reward_void")}

    def _applied_settlements(self) -> list[dict]:
        voided = self._voided_trace_ids()
        out: list[dict] = []
        for rec in self._ledger.by_kind("bandit_settled"):
            if rec["trace_id"] in voided:
                continue
            payload = rec["payload"] if isinstance(rec["payload"], dict) else {}
            if payload.get("applied") is not True:
                continue
            out.append(
                {
                    "trace_id": rec["trace_id"],
                    "hypothesis_id": payload.get("hypothesis_id"),
                    "arm": payload.get("arm"),
                    "reward": self._reward_of(payload),
                    "return_source": payload.get("return_source"),
                }
            )
        return out

    def by_trace(self, trace_id: str) -> dict | None:
        """Per-trace outcome-wiring summary; None when no relevant records."""
        rows = [r for r in self._ledger.by_trace(trace_id) if r["kind"] in self._KINDS]
        if not rows:
            return None
        settled = [r for r in rows if r["kind"] == "bandit_settled"]
        reward_records = sum(1 for r in rows if r["kind"] == "bandit_outcome_reward")
        voided = any(r["kind"] == "bandit_reward_void" for r in rows)
        applied = [r for r in settled if r["payload"].get("applied") is True and not voided]
        last = settled[-1]["payload"] if settled else {}
        return {
            "trace_id": trace_id,
            "voided": voided,
            "settle_records": len(settled),
            "applied_count": len(applied),
            "reward_records": reward_records,
            "cumulative_reward": round(sum(self._reward_of(r["payload"]) for r in applied), 8),
            "arm": last.get("arm"),
            "hypothesis_id": last.get("hypothesis_id"),
        }

    def by_hypothesis(self, hypothesis_id: str) -> dict:
        applied = self._applied_settlements()
        rows = [a for a in applied if a["hypothesis_id"] == hypothesis_id]
        return {
            "hypothesis_id": hypothesis_id,
            "settle_count": len(rows),
            "cumulative_reward": round(sum(a["reward"] for a in rows), 8),
            "traces": [a["trace_id"] for a in rows],
        }

    def by_arm(self, arm: str) -> dict:
        applied = self._applied_settlements()
        rows = [a for a in applied if a["arm"] == arm]
        return {
            "arm": arm,
            "settle_count": len(rows),
            "cumulative_reward": round(sum(a["reward"] for a in rows), 8),
            "traces": [a["trace_id"] for a in rows],
        }
