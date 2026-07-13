from __future__ import annotations

import sqlite3
import warnings
from typing import Protocol, runtime_checkable


@runtime_checkable
class RLTrainer(Protocol):
    async def train(self, dataset_path: str) -> dict: ...


class RuleBasedPositionSizer:
    """Lightweight position-sizing policy derived from historical forecast accuracy.

    This is **not** reinforcement learning. Production offline sizing uses
    ``offline_sizing.py`` (live_alpha ledger). FinRL/GPU sizing is separate
    (``rl/trainer.py``, extra ``[finrl]``).
    """

    async def train(self, dataset_path: str) -> dict:
        stats = _forecast_bucket_stats(dataset_path)
        if stats["samples"] < 20:
            return {
                "status": "insufficient_data",
                "dataset": dataset_path,
                "policy": None,
                "samples": stats["samples"],
            }
        high_conf = stats.get("high_conf_accuracy")
        size_pct = 0.10
        if high_conf is not None:
            if high_conf >= 0.58:
                size_pct = 0.20
            elif high_conf >= 0.54:
                size_pct = 0.15
            elif high_conf < 0.50:
                size_pct = 0.05
        return {
            "status": "trained",
            "dataset": dataset_path,
            "policy": "kelly_fraction_v1",
            "recommended_size_pct_equity": size_pct,
            "overall_accuracy": stats.get("overall_accuracy"),
            "high_conf_accuracy": high_conf,
            "samples": stats["samples"],
        }


def OfflineRLPlaceholder(*args, **kwargs):  # noqa: N802 — deprecated name
    """Deprecated alias for ``RuleBasedPositionSizer`` (not RL)."""
    warnings.warn(
        "OfflineRLPlaceholder is deprecated; use RuleBasedPositionSizer. "
        "This is rule-based sizing, not reinforcement learning.",
        DeprecationWarning,
        stacklevel=2,
    )
    return RuleBasedPositionSizer(*args, **kwargs)


def _forecast_bucket_stats(db_path: str) -> dict:
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT direction_prob, direction_correct
            FROM forecast_records
            WHERE outcome_checked = 1 AND direction_prob IS NOT NULL
            """
        ).fetchall()
    if not rows:
        return {"samples": 0}
    total = len(rows)
    correct = sum(int(r[1] or 0) for r in rows)
    high = [r for r in rows if r[0] is not None and (float(r[0]) >= 0.6 or float(r[0]) <= 0.4)]
    high_correct = sum(int(r[1] or 0) for r in high) if high else 0
    return {
        "samples": total,
        "overall_accuracy": correct / total,
        "high_conf_accuracy": (high_correct / len(high)) if high else None,
    }
