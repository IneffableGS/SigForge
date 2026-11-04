"""HO-TAKER-4H: the frozen H-TAKER-4H on unused history (两段式评估第二批; two-stage batch 2,
CHG-2026-11-015; owner 2026-11-04 "第 1 到 3 项全部都按你的建议去执行").

Frozen with ``docs/research/2026-11-04-holdout-batch-2-preregistration.md``. Same hypothesis and
construction as H-TAKER-4H (``h_newinfo``, amended 2026-11-04), only the signal source differs:

- signal at a 4h decision ``t``: ``log(buy / sell)`` of the USD-M perpetual 4h bar opened at
  ``t - 4h`` (closed at ``t``), ``buy`` = taker buy base volume, ``sell`` = volume - buy. The
  frozen unit sums the same taker volumes from the 5-minute ``takerlongshortRatio`` series over
  ``[t - 4h, t)``;
- forward return: the spot 4h bar opened at ``t``, ``close[t] / close[t - 4h] - 1`` (the v2 panel's);
- book: ``measure.factor_long_short_periods`` (direction long, quantile 0.3, at least two usable
  symbols), net of ``2 x PRODUCTION_CONSERVATIVE_TCA_BPS x turnover`` (the amended cost);
- universe: the 20 symbols of universe v2 (static, as frozen; MATIC until its delisting).

Bars come from Binance Data Vision (``scripts/research/holdout_b2_backfill.py``).
"""
from __future__ import annotations

import math
import sqlite3
from collections.abc import Iterable, Sequence
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS
from sigforge.layer7_evolution.alpha.measure import factor_long_short_periods
from sigforge.layer7_evolution.research import h_newinfo
from sigforge.layer7_evolution.research.data_usage import DATA_USAGE_PATH, holdout_conflicts
from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade

FAMILY_ID = "HOLDOUT-B2"
UNIT_ID = "HO-TAKER-4H"
FROZEN = h_newinfo.UNITS["H-TAKER-4H"]
FACTOR_ID = FROZEN.factor_id
DIRECTION = FROZEN.expected_direction
QUANTILE = h_newinfo.QUANTILE
PERIOD_HOURS = 4.0
BLOCK_SIZE = FROZEN.block_size
V2_SYMBOLS = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT", "ADAUSDT", "DOGEUSDT", "AVAXUSDT", "LINKUSDT",
              "DOTUSDT", "MATICUSDT", "UNIUSDT", "ATOMUSDT", "LTCUSDT", "BCHUSDT", "NEARUSDT", "APTUSDT", "ARBUSDT",
              "OPUSDT", "SUIUSDT")
FAMILIES = ("derivative_metrics", "orderflow")  # taker volume is order-flow information
# decision days, inclusive; the signal reads the day before a decision; order flow 2023-06-01..2023-08-01
# was used (H-OFLOW-CHD); USD-M monthly bars start 2020-01
SEGMENTS: tuple[tuple[date, date], ...] = ((date(2020, 1, 2), date(2023, 5, 31)), (date(2023, 8, 3), date(2025, 9, 30)))
SIGNAL_LOOKBACK_DAYS = 1
MIN_COVERAGE = 0.8
H4_MS = 4 * 3_600_000
BARS_SCHEMA = ("CREATE TABLE IF NOT EXISTS bars_4h (market TEXT, symbol TEXT, open_ms INTEGER, close REAL, "
               "volume REAL, taker_buy REAL, PRIMARY KEY (market, symbol, open_ms))")

Bars = dict[str, dict[int, tuple[float, float, float]]]  # symbol -> open_ms -> (close, volume, taker_buy)


def decision_stamps(segments: Sequence[tuple[date, date]] = SEGMENTS) -> list[int]:
    out: list[int] = []
    for start, end in segments:
        t = int(datetime(start.year, start.month, start.day, tzinfo=timezone.utc).timestamp() * 1000)
        stop = int(datetime(end.year, end.month, end.day, tzinfo=timezone.utc).timestamp() * 1000) + 86_400_000
        while t < stop:
            out.append(t)
            t += H4_MS
    return out


def data_windows(segments: Sequence[tuple[date, date]] = SEGMENTS) -> list[tuple[date, date]]:
    return [(start - timedelta(days=SIGNAL_LOOKBACK_DAYS), end) for start, end in segments]


def unused_check(symbols: Iterable[str] = V2_SYMBOLS, *, segments: Sequence[tuple[date, date]] = SEGMENTS,
                 path: Path | str = DATA_USAGE_PATH, **kw: Any) -> list[dict[str, Any]]:
    hits: dict[str, dict[str, Any]] = {}
    for family in FAMILIES:
        for start, end in data_windows(segments):
            for hit in holdout_conflicts(family, list(symbols), start, end, path=path, **kw):
                hits.setdefault(hit["id"], hit)
    return list(hits.values())


def load_bars(db: Path | str, market: str, symbols: Iterable[str]) -> Bars:
    wanted = set(symbols)
    out: Bars = {s: {} for s in wanted}
    with sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True) as conn:
        for sym, t, close, vol, buy in conn.execute(
                "SELECT symbol, open_ms, close, volume, taker_buy FROM bars_4h WHERE market = ?", (market,)):
            if sym in wanted:
                out[sym][int(t)] = (float(close), float(vol), float(buy))
    return out


def taker_factor(perp: Bars, t: int) -> dict[str, float]:
    """log(buy / sell) of the perpetual bar opened at ``t - 4h`` (closed at ``t``)."""
    out = {}
    for sym, bars in perp.items():
        bar = bars.get(t - H4_MS)
        if bar is None:
            continue
        _, vol, buy = bar
        sell = vol - buy
        if buy > 0 and sell > 0:
            out[sym] = math.log(buy / sell)
    return out


def forward_returns(spot: Bars, t: int) -> dict[str, float]:
    out = {}
    for sym, bars in spot.items():
        now, before = bars.get(t), bars.get(t - H4_MS)
        if now is not None and before is not None and before[0] > 0:
            out[sym] = now[0] / before[0] - 1.0
    return out


class _PanelStore:
    """The factor-store interface ``measure.factor_long_short_periods`` reads, over in-memory panels."""

    def __init__(self, factors: dict[str, dict[str, float]], forwards: dict[str, dict[str, float]]) -> None:
        self._factors, self._forwards = factors, forwards

    def load_panel(self, *, ts: str, exchange: str) -> dict[str, dict[str, float]]:
        return {s: {FACTOR_ID: v} for s, v in self._factors.get(ts, {}).items()}

    def load_forward_returns(self, *, ts: str, exchange: str, horizon: str) -> dict[str, float]:
        return self._forwards.get(ts, {})


def _panels(db: Path | str, segments: Sequence[tuple[date, date]], symbols: Iterable[str]):
    symbols = list(symbols)
    perp, spot = load_bars(db, "um", symbols), load_bars(db, "spot", symbols)
    factors, forwards = {}, {}
    for t in decision_stamps(segments):
        ts = datetime.fromtimestamp(t / 1000, tz=timezone.utc).isoformat()
        factors[ts] = taker_factor(perp, t)
        forwards[ts] = forward_returns(spot, t)
    return factors, forwards


def coverage(db: Path | str, *, segments: Sequence[tuple[date, date]] = SEGMENTS,
             symbols: Iterable[str] = V2_SYMBOLS) -> dict[str, int]:
    """Decision periods, and those with at least two symbols that have a signal and a return."""
    factors, forwards = _panels(db, segments, symbols)
    scorable = sum(1 for ts in factors if sum(1 for s in factors[ts] if s in forwards[ts]) >= 2)
    return {"decision_periods": len(factors), "scorable_periods": scorable}


def build_periods(db: Path | str, *, segments: Sequence[tuple[date, date]] = SEGMENTS,
                  symbols: Iterable[str] = V2_SYMBOLS) -> list[PanelTrade]:
    factors, forwards = _panels(db, segments, symbols)
    rows = factor_long_short_periods(_PanelStore(factors, forwards), exchange="binance", factor_id=FACTOR_ID,
                                     horizon="4h", timestamps=sorted(factors), expected_direction=DIRECTION,
                                     quantile=QUANTILE)
    return [PanelTrade(symbol="portfolio", timestamp=int(datetime.fromisoformat(ts).timestamp()), direction=1,
                       regime="all", gross_bps=gross * 1e4,
                       net_bps=gross * 1e4 - 2 * PRODUCTION_CONSERVATIVE_TCA_BPS * turnover, mae_bps=None)
            for ts, gross, turnover in rows]
