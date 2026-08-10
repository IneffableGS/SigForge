"""Sprint 3B Commit 1: first-order live evidence aggregation (read-only).

Aggregates REAL post-trade data from the evaluation ledger and signal bridge:
fills (count / engines / latest ts), TCA (slippage p50/p95), PnL, and regime
labels. When no real (native/freqtrade) fills exist the report explicitly
states ``NO_LIVE_FILLS_YET`` and never fabricates values. Paper fills are
reported separately as simulated and never count as live evidence.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LIVE_ENGINES = ("native", "freqtrade")
LIVE_LEDGER_KINDS = ("live_alpha", "ft_shadow_alpha")
PAPER_LEDGER_KINDS = ("paper_alpha",)


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * pct))))
    return ordered[idx]


def _bridge_real_fills(
    bridge_path: str | Path | None,
) -> tuple[int, set[str], str | None, list[float]]:
    if not bridge_path or not Path(bridge_path).exists():
        return 0, set(), None, []
    try:
        with sqlite3.connect(f"file:{bridge_path}?mode=ro", uri=True) as conn:
            rows = conn.execute(
                "SELECT engine, filled_at, slippage_bps FROM fill_events "
                "ORDER BY filled_at"
            ).fetchall()
    except sqlite3.Error:
        return 0, set(), None, []
    count = 0
    engines: set[str] = set()
    latest: str | None = None
    slippages: list[float] = []
    for engine, filled_at, slip in rows:
        if engine not in LIVE_ENGINES:
            continue
        count += 1
        engines.add(str(engine))
        if filled_at and (latest is None or str(filled_at) > latest):
            latest = str(filled_at)
        if slip is not None:
            try:
                slippages.append(abs(float(slip)))
            except (TypeError, ValueError):
                continue
    return count, engines, latest, slippages


@dataclass(frozen=True)
class FirstOrderEvidence:
    status: str
    fills: int
    engines: tuple[str, ...]
    latest_fill_ts: str | None
    tca: dict[str, Any] | None
    pnl: dict[str, Any] | None
    regimes: dict[str, int]
    paper_fills: int
    provenance: str = "real_fill_data"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "fills": self.fills,
            "engines": sorted(self.engines),
            "latest_fill_ts": self.latest_fill_ts,
            "tca": self.tca,
            "pnl": self.pnl,
            "regimes": dict(self.regimes),
            "paper_fills": self.paper_fills,
            "provenance": self.provenance,
            "disclaimer": (
                "Real fill data only; paper fills are simulated and never "
                "counted as live evidence."
            ),
        }


def build_first_order_evidence(
    ledger: Any,
    *,
    bridge_path: str | Path | None = None,
) -> FirstOrderEvidence:
    """Read-only first-order evidence from ledger + optional bridge."""
    live_records = [
        r
        for kind in LIVE_LEDGER_KINDS
        for r in (ledger.by_kind(kind) or [])
    ]
    paper_records = [
        r
        for kind in PAPER_LEDGER_KINDS
        for r in (ledger.by_kind(kind) or [])
    ]

    pnls: list[float] = []
    regimes: dict[str, int] = {}
    ledger_latest: str | None = None
    for rec in live_records:
        payload = rec.get("payload") or {}
        value = payload.get("pnl_pct")
        if isinstance(value, (int, float)):
            pnls.append(float(value))
        regime = str(payload.get("regime") or "").strip()
        if regime:
            regimes[regime] = regimes.get(regime, 0) + 1
        created = str(rec.get("created_at") or "")
        if created and (ledger_latest is None or created > ledger_latest):
            ledger_latest = created

    bridge_count, bridge_engines, bridge_latest, slippages = _bridge_real_fills(
        bridge_path
    )
    total_fills = bridge_count
    engines = set(bridge_engines)
    latest = bridge_latest or ledger_latest
    status = (
        "HAS_REAL_FILLS" if total_fills > 0 or live_records else "NO_LIVE_FILLS_YET"
    )

    tca = None
    if slippages:
        tca = {
            "avg_slippage_bps": round(sum(slippages) / len(slippages), 4),
            "p50_slippage_bps": round(_percentile(slippages, 0.5) or 0.0, 4),
            "p95_slippage_bps": round(_percentile(slippages, 0.95) or 0.0, 4),
            "sample_count": len(slippages),
            "provenance": "real_fill_data",
        }
    pnl = None
    if pnls:
        pnl = {
            "count": len(pnls),
            "latest_pnl_pct": round(pnls[-1], 4),
            "mean_pnl_pct": round(sum(pnls) / len(pnls), 4),
            "provenance": "real_fill_data",
        }
    return FirstOrderEvidence(
        status=status,
        fills=total_fills,
        engines=tuple(sorted(engines)),
        latest_fill_ts=latest,
        tca=tca,
        pnl=pnl,
        regimes=regimes,
        paper_fills=len(paper_records),
    )
