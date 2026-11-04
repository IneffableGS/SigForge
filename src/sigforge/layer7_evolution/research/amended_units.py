"""Amended evaluation of the frozen units (owner decision 2026-11-04).

Record: ``docs/research/2026-11-04-unit-amendment-sequential-evaluation.md``; lock:
``docs/audits/2026-11-04-unit-amendment-lock.json``. The frozen preregistrations, their
locks and evaluator files stay untouched; this module imports their definitions.

- Withdrawn before any evaluation: ``H-XREV-4H``, ``H-OFLOW-1H``.
- ``H-TAKER-4H``, ``H-OICONF-4H``, ``H-FUND-4H``: same factor, direction, quantile, universe
  v2 panel and freeze time as frozen; cost ``2 x PRODUCTION_CONSERVATIVE_TCA_BPS x turnover``
  per period (turnover-scaled instead of full turnover); group-sequential looks at
  360 / 720 / 1080 / 2190 periods, one-sided alpha 0.025 / 3 each (Bonferroni over the
  three-unit family).
- ``H-HLPOS-24H``: decision snapshot = first snapshot in [00:00, 03:00) UTC (was the
  first hour only, which the host's standby kept empty); one portfolio period per day =
  mean of that day's BTC / ETH trades; cost unchanged (one round trip per trade); looks
  at 60 / 120 / 180 / 365 days, one-sided alpha 0.025.
- A unit that has not reached a final verdict by ``HARD_STOP_AFTER`` ends as
  ``HARD STOP — DATA BUDGET INSUFFICIENT``.
"""
from __future__ import annotations

import sqlite3
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS
from sigforge.layer7_evolution.alpha.measure import factor_long_short_periods
from sigforge.layer7_evolution.research import h_hlpos, h_newinfo
from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade
from sigforge.layer7_evolution.research.sequential_evaluation import (
    CONTINUE,
    EVIDENCE_MISSING,
    evaluate_sequential,
    obrien_fleming_boundaries,
)
from sigforge.layer7_evolution.research.validation import base_round_trip_cost_bps

AMENDMENT_ID = "UNIT-AMENDMENT-2026-11-04"
WITHDRAWN_UNITS = ("H-XREV-4H", "H-OFLOW-1H")
HARD_STOP_AFTER = date(2028, 1, 31)
HARD_STOP = "HARD STOP — DATA BUDGET INSUFFICIENT"
NEWINFO_FAMILY = ("H-TAKER-4H", "H-OICONF-4H", "H-FUND-4H")
HLPOS_FREEZE_AT = datetime.fromisoformat("2026-10-25T16:00:00+00:00")  # = scripts/research/h_hlpos_evaluate.py
HLPOS_DECISION_WINDOW_HOURS = 3
EXCHANGE = "binance"
SEED = 0
N_BOOT = 2000

__all__ = ["AMENDED_UNITS", "WITHDRAWN_UNITS", "AmendedUnit", "base_round_trip_cost_bps", "evaluate_unit",
           "hlpos_decision_snapshots", "hlpos_periods", "judge", "newinfo_periods"]


@dataclass(frozen=True)
class AmendedUnit:
    unit_id: str
    kind: str  # "newinfo" | "hlpos"
    looks: tuple[int, ...]
    one_sided_alpha: float
    period_hours: float
    block_size: int

    @property
    def boundaries(self) -> tuple[float, ...]:
        return obrien_fleming_boundaries(self.looks, self.one_sided_alpha)


AMENDED_UNITS: dict[str, AmendedUnit] = {
    u.unit_id: u for u in (
        *(AmendedUnit(uid, "newinfo", (360, 720, 1080, 2190), 0.025 / len(NEWINFO_FAMILY), 4.0, 6)
          for uid in NEWINFO_FAMILY),
        AmendedUnit("H-HLPOS-24H", "hlpos", (60, 120, 180, 365), 0.025, 24.0, 3),
    )
}


def newinfo_periods(unit_id: str, factor_store, *, exchange: str, timestamps: Sequence[str]) -> list[PanelTrade]:
    """One long-short period per post-freeze timestamp, net of the turnover actually traded."""
    frozen = h_newinfo.UNITS[unit_id]
    rows = factor_long_short_periods(factor_store, exchange=exchange, factor_id=frozen.factor_id,
                                     horizon=frozen.horizon, timestamps=list(timestamps),
                                     expected_direction=frozen.expected_direction, quantile=h_newinfo.QUANTILE)
    out = []
    for ts, gross, turnover in rows:
        gross_bps = gross * 1e4
        out.append(PanelTrade(symbol="portfolio", timestamp=int(datetime.fromisoformat(ts).timestamp()),
                              direction=1, regime="all", gross_bps=gross_bps,
                              net_bps=gross_bps - 2 * PRODUCTION_CONSERVATIVE_TCA_BPS * turnover, mae_bps=None))
    return out


def hlpos_decision_snapshots(rows: Iterable[dict]) -> dict[str, dict]:
    """date -> the first snapshot row in [00:00, 03:00) UTC of that date."""
    out: dict[str, dict] = {}
    for row in sorted(rows, key=lambda r: r["snapshot_at"]):
        at = datetime.fromisoformat(row["snapshot_at"]).astimezone(timezone.utc)
        if at.hour < HLPOS_DECISION_WINDOW_HOURS:
            out.setdefault(at.date().isoformat(), row)
    return out


def hlpos_periods(positioning: Mapping[str, list[dict]], bars: Mapping[str, list[dict]]) -> list[PanelTrade]:
    """The frozen trade rule with the amended decision window, pooled to one period per day."""
    cost = base_round_trip_cost_bps()
    by_day: dict[date, list[tuple[float, float]]] = defaultdict(list)
    for coin, symbol in h_hlpos.COINS.items():
        daily = hlpos_decision_snapshots(positioning.get(coin, []))
        closes = {b["ts"]: float(b["close"]) for b in bars.get(symbol, [])}
        for _, row in sorted(daily.items()):
            at = datetime.fromisoformat(row["snapshot_at"]).astimezone(timezone.utc)
            if at < HLPOS_FREEZE_AT:
                continue
            prev = daily.get((at.date() - timedelta(days=1)).isoformat())
            now_ratio, prev_ratio = h_hlpos.net_ratio(row), (h_hlpos.net_ratio(prev) if prev else None)
            if now_ratio is None or prev_ratio is None or now_ratio == prev_ratio:
                continue
            direction = 1 if now_ratio > prev_ratio else -1
            entry_ts = at.replace(minute=0, second=0, microsecond=0)
            if entry_ts < at:
                entry_ts += timedelta(hours=1)
            p_in = closes.get(entry_ts.isoformat())
            p_out = closes.get((entry_ts + timedelta(hours=h_hlpos.HORIZON_BARS)).isoformat())
            if p_in is None or p_out is None:
                continue
            gross = direction * (p_out / p_in - 1.0) * 1e4
            by_day[at.date()].append((gross, gross - cost))
    out = []
    for day, trades in sorted(by_day.items()):
        stamp = int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp())
        out.append(PanelTrade(symbol="portfolio", timestamp=stamp, direction=1, regime="all",
                              gross_bps=sum(g for g, _ in trades) / len(trades),
                              net_bps=sum(n for _, n in trades) / len(trades), mae_bps=None))
    return out


def judge(unit: AmendedUnit, periods: Sequence[PanelTrade], *, now: datetime) -> dict[str, Any]:
    result = evaluate_sequential(periods, looks=unit.looks, boundaries=unit.boundaries,
                                 period_hours=unit.period_hours, block_size=unit.block_size, seed=SEED,
                                 n_boot=N_BOOT)
    head = {"unit_id": unit.unit_id, "amendment": AMENDMENT_ID}
    if result["verdict"] in (EVIDENCE_MISSING, CONTINUE) and now.date() > HARD_STOP_AFTER:
        return {**head, "verdict": HARD_STOP, "look": result["look"], "n_periods": result["n_periods"]}
    if result["verdict"] in (EVIDENCE_MISSING, CONTINUE):
        return {**head, **result}
    return {**head, **result, "one_sided_alpha": unit.one_sided_alpha,
            "family": list(NEWINFO_FAMILY) if unit.kind == "newinfo" else [unit.unit_id]}


def _hlpos_inputs(data: Path) -> tuple[dict[str, list[dict]], dict[str, list[dict]]] | None:
    from sigforge.layer1_data.hyperliquid_positioning import DB_PATH
    from sigforge.layer2_factor.v2_panels import OHLCV_DB, PANEL_DIR

    pos_db, bar_db = data / DB_PATH, data / PANEL_DIR / OHLCV_DB
    if not pos_db.is_file() or not bar_db.is_file():
        return None
    positioning: dict[str, list[dict]] = {}
    with sqlite3.connect(f"file:{pos_db.as_posix()}?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        for coin in h_hlpos.COINS:
            positioning[coin] = [dict(r) for r in conn.execute(
                "SELECT * FROM cohort_positioning WHERE cohort = ? AND coin = ? ORDER BY snapshot_at",
                (h_hlpos.COHORT, coin))]
    bars: dict[str, list[dict]] = {}
    with sqlite3.connect(f"file:{bar_db.as_posix()}?mode=ro", uri=True) as conn:
        for symbol in h_hlpos.COINS.values():
            bars[symbol] = [{"ts": ts, "close": close} for ts, close in conn.execute(
                "SELECT ts, close FROM ohlcv_history WHERE symbol = ? AND timeframe = '1h' ORDER BY ts", (symbol,))]
    return positioning, bars


def evaluate_unit(unit_id: str, *, data_dir: Path, now: datetime) -> dict[str, Any]:
    """Current result of one amended unit (``KeyError`` for withdrawn or unknown units)."""
    unit = AMENDED_UNITS[unit_id]
    data = Path(data_dir)
    if unit.kind == "newinfo":
        from sigforge.layer2_factor.store import FactorPanelStore
        from sigforge.layer2_factor.v2_panels import PANEL_DIR

        path = data / PANEL_DIR / h_newinfo.UNITS[unit_id].panel_db
        if not path.is_file():
            return {"unit_id": unit_id, "amendment": AMENDMENT_ID, "verdict": EVIDENCE_MISSING,
                    "reason": f"no panel {path.name}", "n_periods": 0, "next_look": unit.looks[0]}
        store = FactorPanelStore(path)
        stamps = h_newinfo.post_freeze(store.list_timestamps(exchange=EXCHANGE, limit=1_000_000, ascending=True))
        periods = newinfo_periods(unit_id, store, exchange=EXCHANGE, timestamps=stamps)
    else:
        inputs = _hlpos_inputs(data)
        if inputs is None:
            return {"unit_id": unit_id, "amendment": AMENDMENT_ID, "verdict": EVIDENCE_MISSING,
                    "reason": "positioning or bar database missing", "n_periods": 0, "next_look": unit.looks[0]}
        periods = hlpos_periods(*inputs)
    return judge(unit, periods, now=now)
