"""Historical holdout units, first batch (两段式评估第一批; two-stage evaluation, CHG-2026-11-015).

Frozen with ``docs/research/2026-11-04-holdout-batch-1-preregistration.md``. Each unit is a
discovery factor of ``layer2_factor.vision_derivative_factors`` - the same code the discovery
batches ran - held as the factor long-short portfolio of ``factor_screen.long_short_periods``
on the holdout perpetual index, evaluated once on windows the data usage registry shows were
never used for the signal's data families.

Point-in-time by construction:

- decision at 00:00 UTC of day ``D``; the universe is the holdout index month containing ``D``
  (membership from volume data strictly before the month), minus ``excluded_symbols``;
- the factor reads only data available at ``D`` (``vision_derivative_factors``: metric rows at
  least 10 minutes old, funding settled strictly before ``D``);
- the forward return is the USDT-M perpetual's 1d bar of ``D``: ``close[D] / close[D-1] - 1``
  (``close[X]`` closes at ``X + 1`` 00:00);
- net = gross - ``2 x PRODUCTION_CONSERVATIVE_TCA_BPS x turnover`` (the amended units' cost).

``data_windows`` extends each decision segment back by the days the signal reads before its
first decision; ``unused_check`` tests those windows against the registry for every family.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS
from sigforge.layer2_factor.vision_derivative_factors import build_vision_factors
from sigforge.layer7_evolution.alpha.measure import LONG_SHORT_QUANTILE
from sigforge.layer7_evolution.research.data_usage import DATA_USAGE_PATH, holdout_conflicts
from sigforge.layer7_evolution.research.factor_screen import long_short_periods, scored_timestamps
from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade

FAMILY_ID = "HOLDOUT-B1"
PERIOD_HOURS = 24.0
FAMILY_BLOCK_SIZE = 14  # time-block bootstrap block (days), one for the family
MIN_COVERAGE = 0.8  # scorable share of decision days below which the batch is not evaluated
COST_BPS_ROUND_TRIP = PRODUCTION_CONSERVATIVE_TCA_BPS


@dataclass(frozen=True)
class HoldoutUnit:
    unit_id: str
    factor_id: str  # one of vision_derivative_factors.FACTOR_IDS
    window_hours: int  # metric window of the factor
    direction: str  # "long": hold the factor's high end
    rebalance_every: int  # days between rebalances
    quantile: float
    families: tuple[str, ...]  # data families the signal is built from (data_usage.FAMILIES)
    segments: tuple[tuple[date, date], ...]  # decision days, inclusive
    signal_lookback_days: int  # days the signal reads before a decision
    excluded_symbols: tuple[str, ...]
    rationale: str


HOLDOUT_UNITS: tuple[HoldoutUnit, ...] = (
    HoldoutUnit(
        unit_id="HO-TAKER-1D", factor_id="vis_taker_ratio", window_hours=24, direction="long", rebalance_every=1,
        quantile=LONG_SHORT_QUANTILE, families=("derivative_metrics", "orderflow"),
        # metrics exist for all coins but BTC from 2021-12-01; 2023-06-01..2023-08-01 order flow was used
        # (H-OFLOW-CHD), and the signal reads the day before each decision
        segments=((date(2021, 12, 2), date(2023, 5, 31)), (date(2023, 8, 3), date(2025, 9, 30))),
        signal_lookback_days=1, excluded_symbols=(),
        rationale="aggressive buying over the past day continues the next day (order-flow imbalance)",
    ),
    HoldoutUnit(
        unit_id="HO-FUNDING-7D", factor_id="vis_funding_7d", window_hours=24, direction="short", rebalance_every=7,
        quantile=LONG_SHORT_QUANTILE, families=("funding",),
        segments=((date(2020, 9, 1), date(2025, 9, 30)),),
        signal_lookback_days=7, excluded_symbols=("BTCUSDT", "ETHUSDT", "SOLUSDT"),
        rationale="fade a week of expensive longs (crowded positioning), weekly; BTC / ETH / SOL funding was used",
    ),
)


def data_windows(unit: HoldoutUnit) -> list[tuple[date, date]]:
    """Days of signal data each segment reads: from ``signal_lookback_days`` before its first decision."""
    return [(start - timedelta(days=unit.signal_lookback_days), end) for start, end in unit.segments]


def unused_check(unit: HoldoutUnit, symbols: Iterable[str], *, path: Path | str = DATA_USAGE_PATH,
                 **kw: Any) -> list[dict[str, Any]]:
    """Registry uses that overlap the unit's signal data (every family, every window); [] = unused."""
    hits: dict[str, dict[str, Any]] = {}
    wanted = sorted(set(symbols) - set(unit.excluded_symbols))
    for family in unit.families:
        for start, end in data_windows(unit):
            for hit in holdout_conflicts(family, wanted, start, end, path=path, **kw):
                hits.setdefault(hit["id"], hit)
    return list(hits.values())


def decision_days(unit: HoldoutUnit) -> list[date]:
    days: list[date] = []
    for start, end in unit.segments:
        days.extend(start + timedelta(days=i) for i in range((end - start).days + 1))
    return days


def holdout_universe(unit: HoldoutUnit, index_months: Mapping[str, Sequence[str]], day: date) -> tuple[str, ...]:
    """Index members in force on ``day`` (by rank), minus the unit's excluded symbols."""
    return tuple(s for s in index_months.get(day.strftime("%Y-%m"), ()) if s not in unit.excluded_symbols)


def _signal_days(unit: HoldoutUnit, index_months: Mapping[str, Sequence[str]]) -> set[tuple[str, date]]:
    """(symbol, day) of signal data the unit reads: the ``signal_lookback_days`` before each decision."""
    out: set[tuple[str, date]] = set()
    for d in decision_days(unit):
        for s in holdout_universe(unit, index_months, d):
            out.update((s, d - timedelta(days=k)) for k in range(1, unit.signal_lookback_days + 1))
    return out


def required_metrics_days(unit: HoldoutUnit, index_months: Mapping[str, Sequence[str]]) -> set[tuple[str, date]]:
    """Daily Data Vision metrics files the unit reads (none unless its signal uses derivative metrics)."""
    return _signal_days(unit, index_months) if "derivative_metrics" in unit.families else set()


def required_funding_months(unit: HoldoutUnit, index_months: Mapping[str, Sequence[str]]) -> set[tuple[str, str]]:
    """Monthly funding-rate files the unit reads (none unless its signal uses funding)."""
    if "funding" not in unit.families:
        return set()
    return {(s, d.strftime("%Y-%m")) for s, d in _signal_days(unit, index_months)}


def _closes(bars_db: Path | str, symbols: set[str]) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {s: {} for s in symbols}
    with sqlite3.connect(f"file:{Path(bars_db).as_posix()}?mode=ro", uri=True) as conn:
        for sym, day, close in conn.execute("SELECT symbol, day, close FROM daily_bars"):
            if sym in out and close is not None:
                out[sym][day] = float(close)
    return out


def _panels(
    unit: HoldoutUnit,
    *,
    index_months: Mapping[str, Sequence[str]],
    vision_db: Path | str,
    funding_db: Path | str,
    bars_db: Path | str,
    returns: bool,
) -> tuple[dict[str, dict[str, float]], dict[str, dict[str, float]]]:
    """(factors, forwards) per decision timestamp; ``returns=False`` marks available returns with 0.0."""
    days = decision_days(unit)
    universe = {d: holdout_universe(unit, index_months, d) for d in days}
    symbols = sorted({s for members in universe.values() for s in members})
    stamps = {d: datetime(d.year, d.month, d.day, tzinfo=timezone.utc).isoformat() for d in days}
    values = build_vision_factors(vision_db, funding_db, timestamps=list(stamps.values()),
                                  window_hours=unit.window_hours, symbols=symbols)[unit.factor_id]
    closes = _closes(bars_db, set(symbols))
    factors: dict[str, dict[str, float]] = {}
    forwards: dict[str, dict[str, float]] = {}
    for d in days:
        ts = stamps[d]
        today, before = d.isoformat(), (d - timedelta(days=1)).isoformat()
        members = set(universe[d])
        factors[ts] = {s: v for s, v in values.get(ts, {}).items() if s in members}
        # every holdout symbol's return, so a position held past a membership change keeps its return
        forwards[ts] = {s: (c[today] / c[before] - 1.0 if returns else 0.0) for s, c in closes.items()
                        if today in c and before in c and c[before] > 0}
    return factors, forwards


def holdout_coverage(unit: HoldoutUnit, *, index_months: Mapping[str, Sequence[str]], vision_db: Path | str,
                     funding_db: Path | str, bars_db: Path | str) -> dict[str, int]:
    """Decision days and scorable days (``factor_screen.scored_timestamps``), from data availability only."""
    factors, forwards = _panels(unit, index_months=index_months, vision_db=vision_db, funding_db=funding_db,
                                bars_db=bars_db, returns=False)
    scored, _ = scored_timestamps(factors, forwards, baselines={}, risk=None)
    return {"decision_days": len(factors), "scorable_days": len(scored)}


def build_holdout_periods(
    unit: HoldoutUnit,
    *,
    index_months: Mapping[str, Sequence[str]],
    vision_db: Path | str,
    funding_db: Path | str,
    bars_db: Path | str,
) -> tuple[list[PanelTrade], int]:
    """One portfolio period per scored decision day, and the number of degenerate days."""
    factors, forwards = _panels(unit, index_months=index_months, vision_db=vision_db, funding_db=funding_db,
                                bars_db=bars_db, returns=True)
    rows, degenerate = long_short_periods(factors, forwards, direction=unit.direction, quantile=unit.quantile,
                                          rebalance_every=unit.rebalance_every)
    periods = [PanelTrade(symbol="portfolio", timestamp=int(datetime.fromisoformat(ts).timestamp()), direction=1,
                          regime="all", gross_bps=gross, net_bps=gross - 2 * COST_BPS_ROUND_TRIP * turnover,
                          mae_bps=None)
               for ts, gross, turnover in rows]
    return periods, degenerate
