"""Wave F2: Alpha Attribution Engine.

Read-only bucketing of trade outcomes (evaluation-ledger-like records) by
``alpha_ref`` into signal-level PnL / win-rate statistics. Fail-closed: no
alpha refs -> empty report with a reason; non-numeric pnl skipped. Pure
computation - never writes, never changes decisions.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Literal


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
    resolved_count: int
    coverage_ratio: float
    per_alpha: dict[str, AlphaAttribution]
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_trades": self.total_trades,
            "unmatched_trades": self.unmatched_trades,
            "resolved_count": self.resolved_count,
            "coverage_ratio": self.coverage_ratio,
            "per_alpha": {
                ref: attr.to_dict() for ref, attr in sorted(self.per_alpha.items())
            },
            "reasons": list(self.reasons),
        }


@dataclass(frozen=True)
class AttributionCoverageVerdict:
    """P0-G coverage gate verdict (read-only; never blocks the trade path)."""

    passed: bool
    coverage_ratio: float
    unmatched_trades: int
    min_coverage: float
    max_unmatched: int
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "coverage_ratio": self.coverage_ratio,
            "unmatched_trades": self.unmatched_trades,
            "min_coverage": self.min_coverage,
            "max_unmatched": self.max_unmatched,
            "reasons": list(self.reasons),
        }


def evaluate_attribution_coverage(
    report: AlphaAttributionReport,
    *,
    min_coverage: float = 1.0,
    max_unmatched: int = 0,
) -> AttributionCoverageVerdict:
    """Pure P0-G coverage gate: fail-closed on any missing/unmatched evidence.

    Passes only when coverage meets the governance threshold AND unmatched
    trades stay inside the explicit tolerance. An empty report (no trades)
    has coverage 0.0 and therefore never passes (fail-closed).
    """
    try:
        min_coverage = float(min_coverage)
        max_unmatched = int(max_unmatched)
    except (TypeError, ValueError):
        return AttributionCoverageVerdict(
            passed=False,
            coverage_ratio=float(report.coverage_ratio or 0.0),
            unmatched_trades=int(report.unmatched_trades or 0),
            min_coverage=float("nan"),
            max_unmatched=-1,
            reasons=("invalid coverage gate thresholds (fail-closed)",),
        )

    reasons: list[str] = []
    coverage = float(report.coverage_ratio or 0.0)
    unmatched = int(report.unmatched_trades or 0)
    if report.total_trades <= 0:
        reasons.append("no attributable trades (fail-closed)")
    if coverage < min_coverage:
        reasons.append(
            f"coverage {coverage:.4f} below min_coverage {min_coverage:.4f}"
        )
    if unmatched > max_unmatched:
        reasons.append(
            f"unmatched trades {unmatched} above max_unmatched {max_unmatched}"
        )
    return AttributionCoverageVerdict(
        passed=not reasons,
        coverage_ratio=coverage,
        unmatched_trades=unmatched,
        min_coverage=min_coverage,
        max_unmatched=max_unmatched,
        reasons=tuple(reasons),
    )


def build_alpha_attribution(
    records: list[dict[str, Any]],
    *,
    alpha_refs: set[str] | None = None,
    alpha_ref_resolver: Callable[[str], str | None] | None = None,
) -> AlphaAttributionReport:
    if alpha_refs is not None and not alpha_refs:
        return AlphaAttributionReport(
            total_trades=0,
            unmatched_trades=0,
            resolved_count=0,
            coverage_ratio=0.0,
            per_alpha={},
            reasons=("no alpha refs (fail-closed)",),
        )
    auto_collect = alpha_refs is None
    buckets: dict[str, list[float]] = {}
    if alpha_refs:
        buckets = {ref: [] for ref in alpha_refs}
    unmatched = 0
    for record in records:
        payload = record.get("payload") or {}
        alpha_ref = payload.get("alpha_ref")
        if not isinstance(alpha_ref, str) or not alpha_ref:
            alpha_ref = None
            if alpha_ref_resolver is not None:
                correlation_id = (
                    payload.get("correlation_id")
                    or record.get("trace_id")
                    or record.get("correlation_id")
                )
                if correlation_id:
                    try:
                        resolved = alpha_ref_resolver(str(correlation_id))
                        if isinstance(resolved, str) and resolved:
                            alpha_ref = resolved
                    except Exception:  # noqa: BLE001 - fail closed on resolver errors
                        alpha_ref = None
        pnl = payload.get("pnl_pct")
        if not isinstance(pnl, (int, float)):
            if alpha_ref in alpha_refs:
                continue
            unmatched += 1
            continue
        if alpha_ref in buckets:
            buckets[alpha_ref].append(float(pnl))
        elif auto_collect and isinstance(alpha_ref, str) and alpha_ref:
            buckets.setdefault(alpha_ref, []).append(float(pnl))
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
    resolved_count = total
    coverage_ratio = (
        round(resolved_count / (resolved_count + unmatched), 4)
        if (resolved_count + unmatched) > 0
        else 0.0
    )
    return AlphaAttributionReport(
        total_trades=total + unmatched,
        unmatched_trades=unmatched,
        resolved_count=resolved_count,
        coverage_ratio=coverage_ratio,
        per_alpha=per_alpha,
    )


@dataclass(frozen=True)
class DimensionRow:
    key: str
    trades: int
    wins: int
    win_rate: float | None
    total_pnl_pct: float | None
    avg_pnl_pct: float | None
    total_pnl_usdt: float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "trades": self.trades,
            "wins": self.wins,
            "win_rate": self.win_rate,
            "total_pnl_pct": self.total_pnl_pct,
            "avg_pnl_pct": self.avg_pnl_pct,
            "total_pnl_usdt": self.total_pnl_usdt,
        }


def _numeric(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def has_numeric_pnl(record: dict[str, Any]) -> bool:
    """True when payload.pnl_pct is a real number (bool excluded)."""
    return _numeric((record.get("payload") or {}).get("pnl_pct"))


def build_dimension_attribution(
    records: list[dict[str, Any]],
    *,
    dimension: Literal["symbol", "regime"],
) -> list[DimensionRow]:
    """Pure bucketing by record[dimension].

    Records without numeric payload.pnl_pct are excluded (never counted as 0).
    total_pnl_usdt is None when any counted record lacks numeric pnl_usdt.
    """
    if dimension not in ("symbol", "regime"):
        raise ValueError(f"unsupported dimension: {dimension!r}")
    buckets: dict[str, list[tuple[float, Any]]] = {}
    for record in records:
        payload = record.get("payload") or {}
        pnl = payload.get("pnl_pct")
        if not _numeric(pnl):
            continue
        key = record.get(dimension)
        key = key if isinstance(key, str) and key else "(none)"
        buckets.setdefault(key, []).append((float(pnl), payload.get("pnl_usdt")))
    rows: list[DimensionRow] = []
    for key in sorted(buckets):
        items = buckets[key]
        pnls = [p for p, _ in items]
        wins = sum(1 for p in pnls if p > 0)
        usdt = [u for _, u in items]
        total_usdt = round(sum(float(u) for u in usdt), 4) if all(_numeric(u) for u in usdt) else None
        rows.append(
            DimensionRow(
                key=key,
                trades=len(pnls),
                wins=wins,
                win_rate=round(wins / len(pnls), 4),
                total_pnl_pct=round(sum(pnls), 4),
                avg_pnl_pct=round(sum(pnls) / len(pnls), 4),
                total_pnl_usdt=total_usdt,
            )
        )
    return rows
