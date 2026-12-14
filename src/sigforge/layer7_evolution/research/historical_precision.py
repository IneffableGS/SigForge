"""Timestamped historical contract precision registry and PIT guard for research.

Prevents backfilling historical research windows with current live exchangeInfo precision.
A symbol is admissible for a historical window ONLY when an explicit, timestamped precision
snapshot covers ``window_start_ms`` (``effective_from_ms <= window_start_ms`` and
``effective_until_ms is None or effective_until_ms >= window_end_ms``).
Otherwise resolution fails closed with ``BLOCKED_MISSING_HISTORICAL_PRECISION``.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sigforge.core.canonical_json import canonical_json

STATUS_VERIFIED_HISTORICAL = "VERIFIED_HISTORICAL"
STATUS_BLOCKED_MISSING = "BLOCKED_MISSING_HISTORICAL_PRECISION"
STATUS_BLOCKED_FUTURE_ONLY = "BLOCKED_ONLY_FUTURE_PRECISION_SNAPSHOT"

# Symbols whose RC.1 momentum specs (64 total) were blocked due to lack of timestamped
# historical Binance USDT-M precision archives covering 2026-09..2026-11.
RC1_PRECISION_BLOCKED_SYMBOLS: tuple[str, ...] = (
    "1000PEPEUSDT",
    "AAVEUSDT",
    "ENAUSDT",
    "PUMPUSDT",
    "TAOUSDT",
    "UNIUSDT",
    "WLDUSDT",
    "ZECUSDT",
)


@dataclass(frozen=True)
class HistoricalPrecisionRecord:
    """Single timestamped contract precision snapshot from an auditable source."""

    symbol: str
    effective_from_ms: int
    effective_until_ms: int | None
    tick_size: float
    qty_step: float
    min_qty: float
    min_notional: float
    point_value: float = 1.0
    source: str = "archived_exchange_info"
    source_sha256: str = ""
    verified_at_utc: str = ""

    def __post_init__(self) -> None:
        if not str(self.symbol).strip():
            raise ValueError("symbol must be non-empty")
        if self.effective_from_ms <= 0:
            raise ValueError("effective_from_ms must be > 0")
        if self.effective_until_ms is not None and self.effective_until_ms < self.effective_from_ms:
            raise ValueError("effective_until_ms must be >= effective_from_ms")
        if self.tick_size <= 0 or self.qty_step <= 0 or self.min_qty <= 0 or self.point_value <= 0:
            raise ValueError("precision parameters must be strictly positive")
        if self.min_notional < 0:
            raise ValueError("min_notional must be >= 0")

    def covers(self, window_start_ms: int, window_end_ms: int) -> bool:
        if self.effective_from_ms > window_start_ms:
            return False
        if self.effective_until_ms is not None and self.effective_until_ms < window_end_ms:
            return False
        return True

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol.strip().upper(),
            "effective_from_ms": int(self.effective_from_ms),
            "effective_until_ms": int(self.effective_until_ms) if self.effective_until_ms is not None else None,
            "tick_size": float(self.tick_size),
            "qty_step": float(self.qty_step),
            "min_qty": float(self.min_qty),
            "min_notional": float(self.min_notional),
            "point_value": float(self.point_value),
            "source": str(self.source),
            "source_sha256": str(self.source_sha256),
            "verified_at_utc": str(self.verified_at_utc),
        }


@dataclass(frozen=True)
class PrecisionResolution:
    symbol: str
    status: str
    admissible: bool
    record: HistoricalPrecisionRecord | None
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "status": self.status,
            "admissible": self.admissible,
            "reason": self.reason,
            "record": self.record.to_dict() if self.record is not None else None,
        }


class HistoricalPrecisionRegistry:
    """Immutable collection of timestamped historical contract precision records."""

    def __init__(self, records: Iterable[HistoricalPrecisionRecord] = ()) -> None:
        grouped: dict[str, list[HistoricalPrecisionRecord]] = {}
        for rec in records:
            sym = rec.symbol.strip().upper()
            grouped.setdefault(sym, []).append(rec)
        self._records: dict[str, tuple[HistoricalPrecisionRecord, ...]] = {
            sym: tuple(sorted(items, key=lambda r: r.effective_from_ms))
            for sym, items in grouped.items()
        }

    @classmethod
    def from_json(cls, path: Path) -> HistoricalPrecisionRegistry:
        raw = json.loads(path.read_text(encoding="utf-8"))
        rows = raw.get("records", raw) if isinstance(raw, Mapping) else raw
        records = [HistoricalPrecisionRecord(**row) for row in rows]
        return cls(records)

    def digest_sha256(self) -> str:
        payload = [r.to_dict() for sym in sorted(self._records) for r in self._records[sym]]
        return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()

    def resolve(
        self,
        symbol: str,
        *,
        window_start_ms: int,
        window_end_ms: int,
    ) -> PrecisionResolution:
        sym = str(symbol).strip().upper()
        items = self._records.get(sym, ())
        if not items:
            return PrecisionResolution(
                symbol=sym,
                status=STATUS_BLOCKED_MISSING,
                admissible=False,
                record=None,
                reason="no timestamped historical precision snapshot on record; current exchangeInfo backfill prohibited",
            )
        # Pick the most recent snapshot whose effective_from_ms <= window_start_ms and covers window_end_ms.
        covering = [r for r in items if r.covers(window_start_ms, window_end_ms)]
        if covering:
            chosen = covering[-1]
            return PrecisionResolution(
                symbol=sym,
                status=STATUS_VERIFIED_HISTORICAL,
                admissible=True,
                record=chosen,
                reason="verified timestamped historical precision covers full window",
            )
        return PrecisionResolution(
            symbol=sym,
            status=STATUS_BLOCKED_FUTURE_ONLY,
            admissible=False,
            record=None,
            reason=(
                f"available precision snapshots start at {items[0].effective_from_ms} ms "
                f"and do not cover [{window_start_ms}, {window_end_ms}]"
            ),
        )


def audit_universe_historical_precision(
    symbols: Iterable[str],
    *,
    window_start_ms: int,
    window_end_ms: int,
    registry: HistoricalPrecisionRegistry,
) -> dict[str, Any]:
    """Audit a research symbol universe against timestamped historical precision availability."""
    admitted: list[str] = []
    blocked: dict[str, dict[str, Any]] = {}
    resolutions: dict[str, dict[str, Any]] = {}
    for sym in sorted({str(s).strip().upper() for s in symbols}):
        res = registry.resolve(sym, window_start_ms=window_start_ms, window_end_ms=window_end_ms)
        resolutions[sym] = res.to_dict()
        if res.admissible:
            admitted.append(sym)
        else:
            blocked[sym] = res.to_dict()
    return {
        "window_start_ms": int(window_start_ms),
        "window_end_ms": int(window_end_ms),
        "registry_sha256": registry.digest_sha256(),
        "total_symbols": len(resolutions),
        "admitted_count": len(admitted),
        "blocked_count": len(blocked),
        "admitted_symbols": admitted,
        "blocked_symbols": blocked,
        "resolutions": resolutions,
        "backfill_prohibited": True,
    }


__all__ = [
    "HistoricalPrecisionRecord",
    "HistoricalPrecisionRegistry",
    "PrecisionResolution",
    "RC1_PRECISION_BLOCKED_SYMBOLS",
    "STATUS_BLOCKED_FUTURE_ONLY",
    "STATUS_BLOCKED_MISSING",
    "STATUS_VERIFIED_HISTORICAL",
    "audit_universe_historical_precision",
]
