from __future__ import annotations

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.liquidation.rollup_store import get_rollup_store
from sigforge.layer1_data.sources.liquidation.schema import build_liquidation_payload


# 2026-10-26: analyze read a store filled only while each ~30 s analyze process
# was alive (0-0.06% of the collector's 24 h notional) and, ranked first, it
# overrode Coinalyze's full history. A rollup now needs this much of the window.
MIN_WINDOW_COVERAGE = 0.95


class BinanceLiquidationRollupSource:
    """Read 24h liquidation rollups collected from Binance !forceOrder@arr websocket."""

    source_id = "binance_liquidation_rollup"
    data_kind = DataKind.DERIVATIVES

    def __init__(self, *, db_path: str, enabled: bool = True) -> None:
        self._db_path = db_path
        self._enabled = enabled

    async def fetch(self, query: DataQuery) -> dict:
        if not self._enabled:
            return {
                "status": "fetch_failed",
                "reason": "disabled",
                "source": self.source_id,
            }

        store = get_rollup_store(self._db_path)
        coverage = store.coverage_24h()
        if coverage < MIN_WINDOW_COVERAGE:
            return {
                "status": "fetch_failed",
                "reason": "insufficient_coverage",
                "source": self.source_id,
                "window_coverage": round(coverage, 4),
            }
        rollup = store.rollup_24h(query.symbol)
        if not rollup.get("event_count"):
            return {
                "status": "fetch_failed",
                "reason": "no_events_in_window",
                "source": self.source_id,
                "event_count": 0,
            }

        status = "available"
        if rollup.get("event_count", 0) < 3:
            status = "degraded"

        return build_liquidation_payload(
            source=self.source_id,
            long_usd=rollup.get("liquidation_long_usd"),
            short_usd=rollup.get("liquidation_short_usd"),
            total_usd=rollup.get("liquidation_24h_usd"),
            status=status,
            extra={
                "event_count": rollup.get("event_count"),
                "last_event_ts_ms": rollup.get("last_event_ts_ms"),
                "window_coverage": round(coverage, 4),
            },
        )
