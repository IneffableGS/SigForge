"""Santiment social cache reader (disk only; no SanAPI in hot path)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.santiment.onchain import symbol_to_santiment_slug

METRIC_SOCIAL_VOLUME = "social_volume_total"


def _load_metric(cache_dir: Path, slug: str, metric: str) -> dict[str, Any] | None:
    path = cache_dir / slug / f"{metric}.json"
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


class SantimentSocialSource:
    """Read Santiment social_volume_total from local cache into SOCIAL fields."""

    source_id = "santiment_social"
    data_kind = DataKind.SOCIAL

    def __init__(self, cache_dir: Path | str = "") -> None:
        self._cache_dir = Path(cache_dir) if cache_dir else Path()

    async def fetch(self, query: DataQuery) -> dict:
        slug = symbol_to_santiment_slug(query.symbol)
        if slug is None:
            return {"status": "skipped", "reason": "unsupported_asset", "source": self.source_id}

        payload = _load_metric(self._cache_dir, slug, METRIC_SOCIAL_VOLUME)
        if not payload:
            return {"status": "fetch_failed", "reason": "missing_cache", "source": self.source_id}

        try:
            value = float(payload["value"])
        except (KeyError, TypeError, ValueError):
            return {"status": "fetch_failed", "reason": "invalid_cache", "source": self.source_id}

        lag_raw = payload.get("lag_days", 0)
        try:
            lag_days = int(lag_raw)
        except (TypeError, ValueError):
            lag_days = 0

        return {
            "santiment_social_volume": value,
            "lag_days": lag_days,
            "santiment_slug": slug,
            "status": "degraded" if lag_days > 0 else "available",
            "source": self.source_id,
        }
