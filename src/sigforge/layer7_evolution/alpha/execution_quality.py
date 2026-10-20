# src/sigforge/layer7_evolution/alpha/execution_quality.py
"""Execution quality read-only observation (ADR-0306).

Reads recorded slippage_bps from fill records and computes execution_quality
metric for AlphaScorecard. NEVER modifies OMS order generation logic.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import sqlite3
from typing import Any


@dataclass(frozen=True)
class ExecutionQualityObservation:
    """Read-only execution quality observation from fill records.

    Per ADR-0306: observation only, never affects order generation.
    """
    avg_slippage_bps: float
    median_slippage_bps: float
    p95_slippage_bps: float
    sample_count: int
    paper_live_gap_bps: float | None = None
    rationale: str = ""

    def to_metadata(self) -> dict[str, Any]:
        """Convert to metadata for AlphaScorecard / evaluation records."""
        return {
            "execution_quality": {
                "avg_slippage_bps": round(self.avg_slippage_bps, 4),
                "median_slippage_bps": round(self.median_slippage_bps, 4),
                "p95_slippage_bps": round(self.p95_slippage_bps, 4),
                "sample_count": self.sample_count,
                "paper_live_gap_bps": (
                    round(self.paper_live_gap_bps, 4)
                    if self.paper_live_gap_bps is not None
                    else None
                ),
                "observation_only": True,
            }
        }

    def to_scorecard_value(self) -> float:
        """Convert to a 0-1 score for AlphaScorecard.execution_quality.

        Lower slippage = higher quality. Maps avg_slippage_bps:
        - 0 bps -> 1.0 (perfect)
        - 10 bps -> 0.5 (moderate)
        - 20+ bps -> 0.0 (poor)
        """
        if self.sample_count == 0:
            return 0.0
        return max(0.0, min(1.0, 1.0 - self.avg_slippage_bps / 20.0))


class ExecutionQualityObserver:
    """Read-only observer for execution quality from fill records.

    Per ADR-0306:
    - Only reads bridge/store.py recorded slippage_bps
    - Never modifies OMS / order_command_factory / pipeline.py
    - Output feeds into AlphaScorecard.execution_quality dimension
    """

    def __init__(self, bridge_path: str | Path = "data/sigforge_signals.db") -> None:
        self._bridge_path = Path(bridge_path)

    def observe(
        self,
        *,
        symbol: str | None = None,
        limit: int = 500,
    ) -> ExecutionQualityObservation:
        """Read slippage data from fill records and compute quality metrics."""
        if not self._bridge_path.exists():
            return ExecutionQualityObservation(
                avg_slippage_bps=0.0,
                median_slippage_bps=0.0,
                p95_slippage_bps=0.0,
                sample_count=0,
                rationale="No fill records found",
            )

        slippages = self._read_slippage_records(symbol=symbol, limit=limit)

        if not slippages:
            return ExecutionQualityObservation(
                avg_slippage_bps=0.0,
                median_slippage_bps=0.0,
                p95_slippage_bps=0.0,
                sample_count=0,
                rationale="No slippage records in fill table",
            )

        slippages.sort()
        n = len(slippages)
        avg = sum(slippages) / n
        median = slippages[n // 2]
        p95_idx = int(n * 0.95)
        p95 = slippages[min(p95_idx, n - 1)]

        return ExecutionQualityObservation(
            avg_slippage_bps=avg,
            median_slippage_bps=median,
            p95_slippage_bps=p95,
            sample_count=n,
            rationale="Computed from recorded fill slippage_bps (read-only)",
        )

    def _read_slippage_records(
        self,
        *,
        symbol: str | None = None,
        limit: int = 500,
    ) -> list[float]:
        """Read slippage_bps from fill records table."""
        slippages: list[float] = []

        try:
            with sqlite3.connect(self._bridge_path) as conn:
                # Canonical bridge schema uses fill_events (Sprint 2B fix);
                # legacy 'fills' table is kept as a fallback.
                table = "fill_events"
                cursor = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='fill_events'"
                )
                if cursor.fetchone() is None:
                    cursor = conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name='fills'"
                    )
                    if cursor.fetchone() is None:
                        return []
                    table = "fills"

                try:
                    if symbol:
                        if table == "fill_events":
                            rows = conn.execute(
                                "SELECT f.slippage_bps FROM fill_events f "
                                "JOIN signal_intents i ON i.id = f.signal_intent_id "
                                "WHERE i.symbol = ? AND f.slippage_bps IS NOT NULL "
                                "ORDER BY f.id DESC LIMIT ?",
                                (symbol, limit),
                            ).fetchall()
                        else:
                            rows = conn.execute(
                                "SELECT slippage_bps FROM fills WHERE symbol = ? "
                                "AND slippage_bps IS NOT NULL ORDER BY id DESC LIMIT ?",
                                (symbol, limit),
                            ).fetchall()
                    else:
                        rows = conn.execute(
                            f"SELECT slippage_bps FROM {table} WHERE slippage_bps IS NOT NULL ORDER BY id DESC LIMIT ?",
                            (limit,),
                        ).fetchall()
                    slippages = [abs(float(r[0])) for r in rows if r[0] is not None]
                except sqlite3.OperationalError:
                    # Column might not exist
                    return []
        except sqlite3.Error:
            return []

        return slippages

    def compute_paper_live_gap(
        self,
        paper_slippages: list[float],
        live_slippages: list[float],
    ) -> float | None:
        """Compute paper-live execution gap in bps.

        This quantifies the difference between paper trading and live execution
        quality, useful for AlphaScorecard execution_quality dimension.
        """
        if not paper_slippages or not live_slippages:
            return None

        paper_avg = sum(paper_slippages) / len(paper_slippages)
        live_avg = sum(live_slippages) / len(live_slippages)
        return live_avg - paper_avg
