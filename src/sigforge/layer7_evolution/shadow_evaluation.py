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
        *,
        source_kinds: tuple[str, ...] | list[str] | None = None,
    ) -> None:
        self._ledger = ledger
        self._config = config or AlphaEvaluationConfig()
        # Default keeps legacy behavior: shadow_alpha only. Production may
        # explicitly add paper_alpha / ft_shadow_alpha as data sources.
        self._source_kinds = tuple(source_kinds or ("shadow_alpha",))

    def snapshot(
        self,
        *,
        now: datetime | None = None,
        symbol: str = "",
    ) -> dict[str, Any]:
        score_set, window_records = self._aggregate(now=now, symbol=symbol)
        return {
            "alpha_score_set": score_set.to_dict(),
            "families": sorted(score_set),
            "window_records": window_records,
        }

    def score_set(
        self,
        *,
        now: datetime | None = None,
        symbol: str = "",
    ) -> AlphaScoreSet:
        """Object-form AlphaScoreSet (consumable by AL-3 gateway inputs)."""

        score_set, _ = self._aggregate(now=now, symbol=symbol)
        return score_set

    def _aggregate(
        self,
        *,
        now: datetime | None,
        symbol: str,
    ) -> tuple[AlphaScoreSet, int]:
        now = now or datetime.now(timezone.utc)
        try:
            records: list[dict] = []
            for kind in self._source_kinds:
                records.extend(self._ledger.by_kind(kind) or [])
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
        return score_set, len(records)
