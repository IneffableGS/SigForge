"""Shadow evaluation pipeline (Phase AL-1 A).

Aggregates ``shadow_alpha`` ledger records into per-family ``AlphaScoreSet``
snapshots, reusing the Alpha Evaluation Framework. Recommendation/observability
only; never touches trading/OMS.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sigforge.layer7_evolution.alpha.evaluation import (
    AlphaEvaluationConfig,
    AlphaScoreSet,
    _records_since,
    evaluate_alpha_from_records,
)


class ShadowEvaluationPipeline:
    """Aggregate shadow_alpha records -> per-family AlphaScoreSet snapshot."""

    def __init__(
        self,
        ledger: Any,
        config: AlphaEvaluationConfig | None = None,
    ) -> None:
        self._ledger = ledger
        self._config = config or AlphaEvaluationConfig()

    def snapshot(
        self,
        *,
        now: datetime | None = None,
        symbol: str = "",
    ) -> dict[str, Any]:
        now = now or datetime.now(timezone.utc)
        try:
            records = self._ledger.by_kind("shadow_alpha") or []
        except Exception:  # noqa: BLE001 - pipeline must never raise on read
            records = []
        window_start = now - timedelta(days=self._config.window_days)
        records = _records_since(records, window_start)
        if symbol:
            records = [
                r
                for r in records
                if (r.get("payload") or {}).get("symbol") == symbol
            ]

        families: dict[str, list[dict]] = {}
        for rec in records:
            payload = rec.get("payload") or {}
            family = str(payload.get("family") or "shadow")
            families.setdefault(family, []).append(rec)

        scores: dict[str, Any] = {}
        for family, fam_records in families.items():
            scores[family] = evaluate_alpha_from_records(
                fam_records,
                kind="shadow_alpha",
                symbol=symbol,
                config=self._config,
                now=now,
            )
        score_set = AlphaScoreSet(scores=scores)
        return {
            "alpha_score_set": score_set.to_dict(),
            "families": sorted(scores),
            "window_records": len(records),
        }
