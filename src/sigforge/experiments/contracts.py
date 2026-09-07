"""Experiment 0 typed models + canonical fingerprint helpers.

Research/experiment plane only. These objects never carry certification or
authority semantics and this module must never import certification /
execution / strategy authority modules.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Literal

QualityStatus = Literal[
    "READY",
    "DATA_UNAVAILABLE",
    "DATA_INVALID",
    "INSUFFICIENT_HISTORY",
    "STALE_DATA",
]


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


@dataclass(frozen=True)
class ExperimentalMarketDataSnapshot:
    """Typed, immutable, closed-candle market snapshot for Experiment 0."""

    symbol: str
    timeframe: str
    closed_bars: tuple[dict[str, float | int], ...]
    latest_closed_open_time: int | None
    latest_closed_close_time: int | None
    source: str
    source_provenance: str
    quality_status: QualityStatus
    reason: str = ""
    observed_at: int = 0
    fingerprint: str = ""

    @property
    def ready(self) -> bool:
        return self.quality_status == "READY"

    def _canonical_content(self) -> str:
        payload = {
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "closed_bars": self.closed_bars,
            "source": self.source,
            "source_provenance": self.source_provenance,
            "quality_status": self.quality_status,
            "reason": self.reason,
        }
        return canonical_json(payload)

    def compute_fingerprint(self) -> str:
        # observed_at is intentionally excluded: identical market state must
        # yield the same fingerprint regardless of capture time.
        return sha256_hex(self._canonical_content())
