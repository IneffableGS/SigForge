"""Three synchronized clocks for the independent intraday baselines (A09)."""
from __future__ import annotations

import hashlib
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

import numpy as np

from sigforge.core.canonical_json import canonical_json
from sigforge.indicators.bar_integrity import strict_resample_ohlcv
from sigforge.indicators.volatility_trend import atr
from sigforge.layer2_factor.multiscale import HOUR, lagged_residuals, normalized_momentum, standardize

from .intraday_structure_timing import StructureTiming, TimingResult
from .market_snapshot import ContractState, MarketHistory, as_of, eligible_universe
from .volume_profile import BAR_MS, VolumeProfile


@dataclass(frozen=True)
class IntradaySelection:
    decision_ms: int
    model: str
    features: Mapping[str, Mapping[str, float]]
    residual_status: Mapping[str, str]
    scores: Mapping[str, float]
    sides: Mapping[str, int]
    exits: tuple[str, ...]
    excluded: Mapping[str, str]
    bar_fingerprints: Mapping[str, str]
    fingerprint: str
    version: str = "CS-MAPT-INTRA/1"

    @property
    def authorizes_orders(self) -> bool:
        return False


def _complete(ts: np.ndarray, end: int, step: int, count: int) -> bool:
    return bool(len(ts) >= count and ts[-1] == end - step and np.all(np.diff(ts[-count:]) == step))


def select_intraday(
    histories: Mapping[str, MarketHistory], states: Sequence[ContractState], *,
    decision_ms: int, min_quote_24h: float, model: str, benchmark: str = "BTCUSDT",
    held: Mapping[str, int] | None = None,
) -> IntradaySelection:
    """Independent TSMOM, CSMOM and trend-aligned structure admission.

    Decisions are on the 15m boundary. A 1h or 4h feature never consumes a
    forming bucket. Hourly innovations are auxiliary, never silently substituted
    by a daily estimate. Unverifiable revised windows are not used for beta.
    """
    if type(decision_ms) is not int or decision_ms % BAR_MS or model not in ("TSMOM", "CSMOM", "STRUCTURE"):
        raise ValueError("INVALID_INTRADAY_CLOCK_OR_MODEL")
    positions = dict(held or {})
    if any(type(v) is not int or v not in (-1, 1) for v in positions.values()):
        raise ValueError("INVALID_HELD_SIDE")
    u = eligible_universe(histories, states, decision_ms, min_quote_24h=min_quote_24h)
    excluded, rows, residual_status, hashes = dict(u.excluded), {}, {}, {}
    hourly_end = decision_ms // HOUR * HOUR
    four_end = hourly_end // (4 * HOUR) * (4 * HOUR)
    hourly_returns = {}
    for sym, data in u.eligible.items():
        if histories[sym].bars.timeframe_minutes not in (1, 3, 5, 15):
            excluded[sym] = "NO_15M_CLOCK"
            continue
        closed = as_of(histories[sym], decision_ms, minutes=15)
        fast = closed.bars
        hashes[sym] = closed.fingerprint
        if not _complete(fast.ts, decision_ms, BAR_MS, 14):
            excluded[sym] = "MISSING_15M"
            continue
        gaps = np.flatnonzero(np.diff(fast.ts) != BAR_MS)
        first = int(gaps[-1]) + 1 if gaps.size else 0
        a = float(atr(fast.high[first:], fast.low[first:], fast.close[first:])[-1])
        if not math.isfinite(a) or a <= 0:
            excluded[sym] = "INVALID_ATR"
            continue
        four = strict_resample_ohlcv(data.slice(max(0, len(data) - 32)), 240).series
        if not _complete(four.ts, four_end, 4 * HOUR, 7) or not _complete(data.ts, hourly_end, HOUR, 25):
            excluded[sym] = "MISSING_HIGHER_CLOCK"
            continue
        trend = normalized_momentum(np.diff(np.log(four.close[-7:])))
        r = np.diff(np.log(data.close[-745:]))
        momenta = {f"momentum_{h}h": normalized_momentum(r[-h:]) for h in (4, 12, 24)}
        if trend is None or any(m is None for m in momenta.values()):
            excluded[sym] = "DEGENERATE_MOMENTUM"
            continue
        rows[sym] = {"trend_4h": trend, "atr_15m": a, **momenta}
        if not _complete(data.ts, hourly_end, HOUR, 745):
            residual_status[sym] = "INSUFFICIENT_30D_FIT"
        elif any(rev.available_at_ms <= decision_ms and rev.open_ms >= hourly_end - 745 * HOUR
                 for rev in histories[sym].revisions):
            residual_status[sym] = "UNSEALED_REVISIONS"
        else:
            # A late constituent minute must not enter a historical hourly fit.
            raw = histories[sym].bars
            start, end = np.searchsorted(raw.ts, [hourly_end - 745*HOUR, hourly_end])
            if np.any(histories[sym].available_at_ms[start:end] > (raw.ts[start:end] // HOUR + 1) * HOUR):
                residual_status[sym] = "LATE_HOURLY_PUBLICATION"
            else:
                hourly_returns[sym] = r
    for s, row in rows.items():
        if s in residual_status:
            continue
        if s == benchmark:
            residual_status[s] = "SELF_BENCHMARK"
        elif benchmark not in hourly_returns:
            residual_status[s] = "MISSING_BENCHMARK"
        else:
            residual_status[s] = lagged_residuals(hourly_returns[s], hourly_returns[benchmark], row,
                                                  "INSUFFICIENT_30D_FIT", hourly=True)

    scores, sides = {}, {}
    if model == "TSMOM":
        scores = {s: v["trend_4h"] for s, v in rows.items()}
        sides = {s: 1 if x > 0 else -1 for s, x in scores.items() if x != 0}
    else:
        columns = [standardize({s: v[f"momentum_{h}h"] for s, v in rows.items()}) for h in (4, 12, 24)]
        if len(rows) < 10 or not all(columns):
            excluded.update(dict.fromkeys(rows, "INSUFFICIENT_RANKS"))
        else:
            scores = {s: math.fsum(c[s] for c in columns) / 3 for s in rows}
            names = sorted(rows, key=lambda s: (-scores[s], s))
            n = len(names)
            if scores[names[0]] - scores[names[-1]] <= 1e-12:
                excluded.update(dict.fromkeys(rows, "CONSTANT_RANK"))
            else:
                enter, retain = (3*n + 9)//10, (n+1)//2
                for i, s in enumerate(names):
                    old = positions.get(s, 0)
                    side = 1 if i < enter else -1 if i >= n - enter else 0
                    if old and (i if old > 0 else n-1-i) < retain:
                        side = old
                    if side and (model != "STRUCTURE" or side * rows[s]["trend_4h"] > 0):
                        sides[s] = side
                    else:
                        excluded[s] = "OUTSIDE_OR_MISALIGNED"
    for s, side in positions.items():
        if s in sides and sides[s] != side:
            sides.pop(s)
            excluded[s] = "EXIT_BEFORE_REVERSAL"
    digest = hashlib.sha256(canonical_json({
        "hourly": u.fingerprint, "15m": hashes, "model": model, "held": positions,
        "benchmark": benchmark, "residual_status": residual_status, "features": rows,
    }).encode()).hexdigest()
    return IntradaySelection(
        decision_ms, model, MappingProxyType({s: MappingProxyType(v) for s, v in rows.items()}),
        MappingProxyType(residual_status), MappingProxyType(scores), MappingProxyType(sides),
        tuple(sorted(positions.keys() - sides.keys())), MappingProxyType(excluded), MappingProxyType(hashes), digest,
    )


def update_structure(
    selection: IntradaySelection, history: MarketHistory, tracker: StructureTiming, *,
    previous: VolumeProfile, risk_valid: bool, cost_per_unit: float,
) -> TimingResult:
    """Feed every 15m close, including changes in admission or a missing bar."""
    if selection.model != "STRUCTURE":
        raise ValueError("STRUCTURE_MODEL_REQUIRED")
    sym = tracker.symbol
    closed = as_of(history, selection.decision_ms, minutes=15)
    if sym in selection.features and closed.fingerprint != selection.bar_fingerprints[sym]:
        raise ValueError("INCONSISTENT_INTRADAY_VINTAGE")
    return tracker.update(
        closed, decision_ms=selection.decision_ms,
        previous=previous, atr=selection.features.get(sym, {}).get("atr_15m", math.nan),
        direction_allowed=selection.sides.get(sym) == tracker.side,
        risk_valid=risk_valid, cost_per_unit=cost_per_unit,
    )
