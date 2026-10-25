"""Shadow portfolio layer (Phase AL-1 D).

Multi-strategy / multi-symbol virtual portfolio aggregation over
``shadow_alpha`` ledger records. Computes portfolio PnL, Sharpe (non-annualized
and annualized), and max drawdown from per-day return series, plus per-family
(strategy) and per-symbol breakdowns. Read-only observability: never touches
OMS / exchange / truth / safety.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from sigforge.layer2_forecast.risk_metrics import sharpe as sharpe_ratio


_ANNUALIZATION_FACTOR = math.sqrt(365.0)


@dataclass(frozen=True)
class ShadowPortfolioConfig:
    window_days: int = 30
    sharpe_rf: float = 0.0


@dataclass(frozen=True)
class ShadowSeriesStats:
    records: int = 0
    pnl: float = 0.0
    return_pct: float | None = None
    volatility: float | None = None
    sharpe: float | None = None
    annualized_sharpe: float | None = None
    max_drawdown: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "records": self.records,
            "pnl": self.pnl,
            "return_pct": self.return_pct,
            "volatility": self.volatility,
            "sharpe": self.sharpe,
            "annualized_sharpe": self.annualized_sharpe,
            "max_drawdown": self.max_drawdown,
        }


@dataclass(frozen=True)
class ShadowPortfolioMetrics:
    total_pnl: float
    records: int
    days: int
    window_days: int
    portfolio: ShadowSeriesStats = field(default_factory=ShadowSeriesStats)
    strategies: dict[str, ShadowSeriesStats] = field(default_factory=dict)
    symbols: dict[str, ShadowSeriesStats] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_pnl": self.total_pnl,
            "records": self.records,
            "days": self.days,
            "window_days": self.window_days,
            "portfolio": self.portfolio.to_dict(),
            "strategies": {k: v.to_dict() for k, v in self.strategies.items()},
            "symbols": {k: v.to_dict() for k, v in self.symbols.items()},
        }


def _max_drawdown(daily_returns: list[float]) -> float:
    peak = 0.0
    mdd = 0.0
    cum = 0.0
    for r in daily_returns:
        cum += r
        peak = max(peak, cum)
        if peak > 0:
            mdd = max(mdd, (peak - cum) / peak)
    return mdd


def _daily_returns(records: list[dict]) -> list[float]:
    """Mean return_pct per calendar day (additive cumulative approximation)."""

    per_day: dict[str, list[float]] = {}
    for rec in records:
        payload = rec.get("payload") or {}
        ret = payload.get("return_pct")
        if ret is None:
            continue
        try:
            ret = float(ret)
        except (TypeError, ValueError):
            continue
        created = str(rec.get("created_at") or "")
        day = created[:10] if created else "unknown"
        per_day.setdefault(day, []).append(ret)
    return [sum(v) / len(v) for v in per_day.values()]


def _stats(records: list[dict], *, rf: float) -> ShadowSeriesStats:
    daily = _daily_returns(records)
    pnl = 0.0
    for rec in records:
        value = (rec.get("payload") or {}).get("pnl")
        if value is not None:
            try:
                pnl += float(value)
            except (TypeError, ValueError):
                pass
    return _stats_from_daily(
        daily,
        records=len(records),
        pnl=pnl,
        rf=rf,
    )


def _stats_from_daily(
    daily: list[float],
    *,
    records: int,
    pnl: float,
    rf: float,
) -> ShadowSeriesStats:
    if not daily:
        return ShadowSeriesStats(records=records, pnl=pnl)
    mean = sum(daily) / len(daily)
    std = math.sqrt(sum((r - mean) ** 2 for r in daily) / (len(daily) - 1)) if len(daily) > 1 else 0.0
    sharpe = sharpe_ratio([r - rf for r in daily])
    annualized = sharpe * _ANNUALIZATION_FACTOR if sharpe is not None else None
    return ShadowSeriesStats(
        records=records,
        pnl=pnl,
        return_pct=sum(daily),
        volatility=std,
        sharpe=sharpe,
        annualized_sharpe=annualized,
        max_drawdown=_max_drawdown(daily),
    )


def _records_since(records: list[dict], since: datetime) -> list[dict]:
    since_iso = since.isoformat()
    return [
        r
        for r in records
        if str(r.get("created_at") or "") >= since_iso
    ]


class ShadowPortfolioService:
    """Aggregate shadow_alpha ledger records into portfolio metrics (read-only)."""

    def __init__(
        self,
        ledger: Any,
        config: ShadowPortfolioConfig | None = None,
        *,
        source_kinds: tuple[str, ...] | list[str] | None = None,
    ) -> None:
        self._ledger = ledger
        self._config = config or ShadowPortfolioConfig()
        self._source_kinds = tuple(source_kinds or ("shadow_alpha",))

    def metrics(self, *, now: datetime | None = None) -> ShadowPortfolioMetrics:
        now = now or datetime.now(timezone.utc)
        try:
            records: list[dict] = []
            for kind in self._source_kinds:
                records.extend(self._ledger.by_kind(kind) or [])
        except Exception:  # noqa: BLE001 - portfolio metrics never raise on read
            records = []
        window_start = now - timedelta(days=self._config.window_days)
        records = _records_since(list(records), window_start)

        by_family: dict[str, list[dict]] = {}
        by_symbol: dict[str, list[dict]] = {}
        for rec in records:
            payload = rec.get("payload") or {}
            family = str(payload.get("family") or "shadow")
            symbol = str(payload.get("symbol") or "")
            by_family.setdefault(family, []).append(rec)
            if symbol:
                by_symbol.setdefault(symbol, []).append(rec)

        strategies = {
            family: _stats(fam_records, rf=self._config.sharpe_rf)
            for family, fam_records in by_family.items()
        }
        symbols = {
            symbol: _stats(sym_records, rf=self._config.sharpe_rf)
            for symbol, sym_records in by_symbol.items()
        }

        # Equal-weight strategy portfolio: for each day, mean of family daily means.
        per_day_families: dict[str, dict[str, list[float]]] = {}
        for rec in records:
            payload = rec.get("payload") or {}
            ret = payload.get("return_pct")
            if ret is None:
                continue
            try:
                ret = float(ret)
            except (TypeError, ValueError):
                continue
            family = str(payload.get("family") or "shadow")
            day = str(rec.get("created_at") or "")[:10] or "unknown"
            per_day_families.setdefault(day, {}).setdefault(family, []).append(ret)
        portfolio_daily: list[float] = []
        for vals in per_day_families.values():
            family_means = [sum(v) / len(v) for v in vals.values()]
            portfolio_daily.append(sum(family_means) / len(family_means))
        portfolio = _stats_from_daily(
            portfolio_daily,
            records=len(records),
            pnl=sum(s.pnl for s in strategies.values()),
            rf=self._config.sharpe_rf,
        )
        days = len(
            {str(r.get("created_at") or "")[:10] for r in records}
        )
        total_pnl = sum(s.pnl for s in strategies.values())
        return ShadowPortfolioMetrics(
            total_pnl=total_pnl,
            records=len(records),
            days=days,
            window_days=self._config.window_days,
            portfolio=portfolio,
            strategies=strategies,
            symbols=symbols,
        )

    def snapshot(self, *, now: datetime | None = None) -> dict[str, Any]:
        metrics = self.metrics(now=now)
        return {
            "shadow_portfolio": metrics.to_dict(),
            "recommendation_only": True,
        }
