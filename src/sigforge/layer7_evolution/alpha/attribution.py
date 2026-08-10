"""Wave F2: Alpha Attribution Engine.

Read-only bucketing of trade outcomes (evaluation-ledger-like records) by
``alpha_ref`` into signal-level PnL / win-rate statistics. Fail-closed: no
alpha refs -> empty report with a reason; non-numeric pnl skipped. Pure
computation - never writes, never changes decisions.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AlphaAttribution:
    alpha_ref: str
    trades: int
    wins: int
    win_rate: float
    total_pnl_pct: float
    avg_pnl_pct: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "alpha_ref": self.alpha_ref,
            "trades": self.trades,
            "wins": self.wins,
            "win_rate": self.win_rate,
            "total_pnl_pct": self.total_pnl_pct,
            "avg_pnl_pct": self.avg_pnl_pct,
        }


@dataclass(frozen=True)
class AlphaAttributionReport:
    total_trades: int
    unmatched_trades: int
    per_alpha: dict[str, AlphaAttribution]
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_trades": self.total_trades,
            "unmatched_trades": self.unmatched_trades,
            "per_alpha": {
                ref: attr.to_dict() for ref, attr in sorted(self.per_alpha.items())
            },
            "reasons": list(self.reasons),
        }


def build_alpha_attribution(
    records: list[dict[str, Any]],
    *,
    alpha_refs: set[str],
) -> AlphaAttributionReport:
    if not alpha_refs:
        return AlphaAttributionReport(
            total_trades=0,
            unmatched_trades=0,
            per_alpha={},
            reasons=("no alpha refs (fail-closed)",),
        )
    buckets: dict[str, list[float]] = {ref: [] for ref in alpha_refs}
    unmatched = 0
    for record in records:
        payload = record.get("payload") or {}
        alpha_ref = payload.get("alpha_ref")
        pnl = payload.get("pnl_pct")
        if not isinstance(pnl, (int, float)):
            if alpha_ref in alpha_refs:
                continue
            unmatched += 1
            continue
        if alpha_ref in buckets:
            buckets[alpha_ref].append(float(pnl))
        else:
            unmatched += 1
    per_alpha: dict[str, AlphaAttribution] = {}
    total = 0
    for ref, pnls in buckets.items():
        if not pnls:
            continue
        wins = sum(1 for p in pnls if p > 0)
        total += len(pnls)
        per_alpha[ref] = AlphaAttribution(
            alpha_ref=ref,
            trades=len(pnls),
            wins=wins,
            win_rate=round(wins / len(pnls), 4),
            total_pnl_pct=round(sum(pnls), 4),
            avg_pnl_pct=round(sum(pnls) / len(pnls), 4),
        )
    return AlphaAttributionReport(
        total_trades=total + unmatched,
        unmatched_trades=unmatched,
        per_alpha=per_alpha,
    )
