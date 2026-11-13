"""Divergence reversal at a key level: setups, fills and the decision statistic of the one-time test
(owner 2026-11-13, CHG-2026-11-076). Research only: it places no order and nothing here is an execution path.

The rules are the declared spec's (``config/research/studies/2026-11-13-divergence-reversal.json``); this module
only applies them. A short setup:

1. two confirmed fractal highs of the structure bars, H1 then H2, a declared number of bars apart, H2 higher
   than H1 while the MACD line at H2 is lower than at H1 (the divergence);
2. H2 within a fraction of the hourly ATR of a key level: the previous day's high, the high of the previous
   twenty days, or an hourly fractal high of the last ten days;
3. the entry is a stop order one tick under the 23.6% retracement of the leg from the low between the two
   highs up to H2; it is void once price trades above H2;
4. the stop is one tick above H2; half is closed at the 38.2% and the rest at the 66% retracement of the
   larger swing; after the first target the stop moves to break-even; a time stop closes what is left.

A long setup is the short setup of the mirrored bars (``intraday_structure.mirror``): one code path, the same
parameters. Fills are simulated on one-minute bars with the conservative conventions the spec lists (the stop
before a target inside one bar; a gap fills at the bar's open).

Results are in risk units: the net profit per unit divided by the distance from the fill to the initial stop.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from sigforge.layer7_evolution.research.intraday_structure import (
    DAY_MS,
    MINUTE_MS,
    Bars,
    atr,
    macd_line,
    mirror,
    resample,
    rsi,
    swing_highs,
)

SHORT, LONG = "short", "long"
VERDICT_PASS, VERDICT_NOT_ENTERED = "PASS", "NOT_ENTERED"


@dataclass(frozen=True)
class Setup:
    """One setup in real prices. ``extreme`` is H2 for a short and L2 for a long."""

    side: str
    t0: int  # when the second swing is confirmed and the entry order starts working (ms)
    expires: int  # when the order stops working: its validity, or the next setup of the same side
    extreme: float
    trigger: float
    stop: float
    target_1: float
    target_2: float
    rsi_divergence: bool
    volume_divergence: bool


@dataclass(frozen=True)
class Trade:
    symbol: str
    side: str
    setup_t0: int
    entry_ts: int
    exit_ts: int
    fill: float
    stop: float
    risk: float
    exits: tuple[tuple[float, float, str], ...]  # (share, price, reason)
    r_base: float
    r_stress: float
    bps_base: float
    outcome: str
    truncated: bool
    rsi_divergence: bool
    volume_divergence: bool


def _short_setups(m1: Bars, tick: float, spec: Mapping[str, Any]) -> list[tuple]:
    """Short setups of ``m1`` in its own coordinates: (t0, valid_until, H2, trigger, stop, target_1, target_2,
    rsi divergence, volume divergence)."""
    frames, swing, key, div = spec["timeframes"], spec["swing"], spec["key_level"], spec["divergence"]
    k = int(swing["fractal_bars"])
    structure = resample(m1, int(frames["structure_minutes"]))
    hourly = resample(m1, int(frames["hour_minutes"]))
    daily = resample(m1, 1440)
    if len(structure) < 2 * k + 1 or len(hourly) == 0:
        return []
    macd = macd_line(structure.close, int(div["macd_fast"]), int(div["macd_slow"]))
    strength = rsi(structure.close, int(div["recorded_only"]["rsi_period"]))
    hourly_atr = atr(hourly.high, hourly.low, hourly.close, int(key["atr_period_hours"]))
    hk = int(key["hourly_fractal_bars"])
    hourly_swings = swing_highs(hourly.high, hk)
    hourly_swing_usable = hourly.close_ts[hourly_swings + hk] if len(hourly_swings) else np.array([], dtype=np.int64)
    hourly_swing_ts, hourly_swing_high = hourly.ts[hourly_swings], hourly.high[hourly_swings]
    swings = swing_highs(structure.high, k)
    warmup = 5 * int(div["macd_slow"])  # structure bars before the MACD line has settled
    entry, exit_ = spec["entry"], spec["exit"]
    targets = exit_["targets"]
    out = []
    for previous, current in zip(swings[:-1], swings[1:]):
        if previous < warmup or not swing["min_bars_between"] <= current - previous <= swing["max_bars_between"]:
            continue
        h1, h2 = structure.high[previous], structure.high[current]
        if not h2 > h1 or not macd[current] < macd[previous]:
            continue
        t0 = int(structure.close_ts[current + k])  # the swing exists only once its right-hand bars have closed
        # --- the key level: every level is known at t0 ---
        hour = int(np.searchsorted(hourly.close_ts, t0, side="right")) - 1
        if hour < 0 or not np.isfinite(hourly_atr[hour]):
            continue
        today = t0 // DAY_MS * DAY_MS
        first_day = today - int(key["daily_lookback_days"]) * DAY_MS
        if len(daily) == 0 or daily.ts[0] > first_day:
            continue  # not twenty earlier days of history yet
        before = (daily.ts >= first_day) & (daily.ts < today)
        levels = [float(daily.high[before].max())] if before.any() else []
        yesterday = daily.ts == today - DAY_MS
        if yesterday.any():
            levels.append(float(daily.high[yesterday][0]))
        recent = (hourly_swing_usable <= t0) & (hourly_swing_ts >= t0 - int(key["hourly_lookback_days"]) * DAY_MS)
        levels += [float(v) for v in hourly_swing_high[recent]]
        reach = float(key["within_atr"]) * float(hourly_atr[hour])
        if not any(abs(h2 - level) <= reach for level in levels):
            continue
        # --- entry, stop, targets ---
        low_between = float(structure.low[previous:current + 1].min())
        trigger = h2 - float(entry["fib"]) * (h2 - low_between) - int(entry["ticks_beyond"]) * tick
        stop = h2 + int(exit_["stop_ticks_beyond"]) * tick
        swing_start = int(structure.ts[current]) - int(exit_["big_swing_lookback_days"]) * DAY_MS
        if m1.ts[0] > swing_start:
            continue  # the larger swing needs its full lookback
        a = int(np.searchsorted(m1.ts, swing_start, side="left"))
        b = int(np.searchsorted(m1.ts, int(structure.close_ts[current]), side="left"))
        big_low = float(m1.low[a:b].min())
        target_1 = h2 - float(targets[0]["fib"]) * (h2 - big_low)
        target_2 = h2 - float(targets[1]["fib"]) * (h2 - big_low)
        if not target_2 < target_1 < trigger < h2:
            continue  # the larger swing is not larger than the local leg: no room for the targets
        out.append((t0, t0 + int(entry["valid_minutes"]) * MINUTE_MS, float(h2), trigger, stop, target_1, target_2,
                    bool(strength[current] < strength[previous]),
                    bool(structure.volume[current] < structure.volume[previous])))
    return out


def find_setups(m1: Bars, tick: float, spec: Mapping[str, Any]) -> list[Setup]:
    """Every setup of both sides in time order. A newer setup of the same side replaces the pending one."""
    found: list[Setup] = []
    for side, bars, sign in ((SHORT, m1, 1.0), (LONG, mirror(m1), -1.0)):
        rows = _short_setups(bars, tick, spec)
        for n, (t0, valid_until, extreme, trigger, stop, target_1, target_2, by_rsi, by_volume) in enumerate(rows):
            expires = min(valid_until, rows[n + 1][0]) if n + 1 < len(rows) else valid_until
            found.append(Setup(side, t0, expires, sign * extreme, sign * trigger, sign * stop, sign * target_1,
                               sign * target_2, by_rsi, by_volume))
    return sorted(found, key=lambda s: (s.t0, s.side))


def _entry(setup: Setup, bars: Bars, sign: float) -> tuple[int, float] | None:
    """(bar index, fill price) of the entry in short coordinates, or ``None`` when the order is voided or
    expires. ``bars`` and the setup's levels are multiplied by ``sign`` (-1 mirrors a long into a short)."""
    extreme, trigger = sign * setup.extreme, sign * setup.trigger
    a = int(np.searchsorted(bars.ts, setup.t0, side="left"))
    b = int(np.searchsorted(bars.ts, setup.expires, side="left"))
    for i in range(a, b):
        if bars.low[i] <= trigger:
            return i, float(min(trigger, bars.open[i]))  # a bar that opens beyond the trigger fills at its open
        if bars.high[i] > extreme:
            return None  # a new extreme first: the structure is no longer the one the order was built on
    return None


def _path(setup: Setup, bars: Bars, sign: float, at: int, fill: float, spec: Mapping[str, Any]) -> dict[str, Any]:
    """The exits of one position in short coordinates: [(share, price, reason)], the exit bar and the outcome."""
    exit_ = spec["exit"]
    cost = float(spec["costs_bps_per_side"]["base"]) / 1e4
    stop = sign * setup.stop
    targets = (sign * setup.target_1, sign * setup.target_2)
    shares = (float(exit_["targets"][0]["share"]), float(exit_["targets"][1]["share"]))
    breakeven = fill * (1 - sign * cost) / (1 + sign * cost)  # where the remainder nets zero at the base cost
    deadline = int(bars.ts[at]) + int(exit_["time_stop_hours"]) * 60 * MINUTE_MS
    exits: list[tuple[float, float, str]] = []
    first_done = False
    level = stop
    i = at
    last = len(bars) - 1
    while True:
        reference = fill if i == at else float(bars.open[i])  # where the bar starts for this position
        remaining = shares[1] if first_done else 1.0
        if bars.high[i] >= level:  # the stop is taken before a target inside one bar
            price = level if i == at else max(level, reference)
            exits.append((remaining, float(price), "breakeven" if first_done else "stop"))
            return {"exits": exits, "bar": i, "outcome": "target_1_then_breakeven" if first_done else "stop",
                    "truncated": False}
        if not first_done and bars.low[i] <= targets[0]:
            exits.append((shares[0], float(min(targets[0], reference)), "target_1"))
            first_done = True
            if exit_.get("breakeven_after_first_target"):
                level = breakeven
                if bars.high[i] >= level:  # the same bar also trades at break-even: assume the remainder went there
                    exits.append((shares[1], float(level), "breakeven"))
                    return {"exits": exits, "bar": i, "outcome": "target_1_then_breakeven", "truncated": False}
        if first_done and bars.low[i] <= targets[1]:
            exits.append((shares[1], float(min(targets[1], reference)), "target_2"))
            return {"exits": exits, "bar": i, "outcome": "target_2", "truncated": False}
        if i == last or bars.ts[i + 1] > deadline:
            remaining = shares[1] if first_done else 1.0
            exits.append((remaining, float(bars.close[i]), "time_stop"))
            truncated = i == last and int(bars.close_ts[i]) < deadline  # the data ended before the time stop
            return {"exits": exits, "bar": i, "outcome": "target_1_then_time_stop" if first_done else "time_stop",
                    "truncated": bool(truncated)}
        i += 1


def _net(fill: float, exits: Sequence[tuple[float, float, str]], cost: float) -> float:
    """Net profit per unit of a short in short coordinates: the price moves in its favour minus both sides' cost."""
    gross = sum(share * (fill - price) for share, price, _ in exits)
    return gross - cost * abs(fill) - cost * sum(share * abs(price) for share, price, _ in exits)


def simulate(symbol: str, m1: Bars, setups: Sequence[Setup], spec: Mapping[str, Any], *, first_entry: int,
             last_entry: int) -> tuple[list[Trade], dict[str, int]]:
    """The trades of one symbol and what happened to every setup. One position at a time; the daily limits count
    entries by the UTC day of the entry and losing trades by the UTC day of their exit."""
    limits, costs = spec["limits"], spec["costs_bps_per_side"]
    base, stress = float(costs["base"]) / 1e4, float(costs["stress"]) / 1e4
    views = {SHORT: (m1, 1.0), LONG: (mirror(m1), -1.0)}
    counts = {"setups": len(setups), "outside_window": 0, "void_or_expired": 0, "position_open": 0,
              "daily_limit": 0, "trades": 0}
    candidates = []
    for setup in setups:
        bars, sign = views[setup.side]
        found = _entry(setup, bars, sign)
        if found is None:
            counts["void_or_expired"] += 1
            continue
        candidates.append((int(bars.ts[found[0]]), found[0], found[1], setup))
    trades: list[Trade] = []
    entries_by_day: dict[int, int] = {}
    closed: list[tuple[int, bool]] = []  # (exit time, lost)
    busy_until = -1
    for entry_ts, at, fill, setup in sorted(candidates, key=lambda c: (c[0], c[3].side)):
        if not first_entry <= entry_ts <= last_entry:
            counts["outside_window"] += 1
            continue
        if entry_ts < busy_until:  # the bar that opens when the last position closed is free again
            counts["position_open"] += 1
            continue
        day = entry_ts // DAY_MS
        lost_today = sum(1 for when, lost in closed if lost and when // DAY_MS == day and when <= entry_ts)
        if entries_by_day.get(day, 0) >= int(limits["max_trades_per_symbol_per_day"]) or \
                lost_today >= int(limits["stop_after_losing_trades_per_day"]):
            counts["daily_limit"] += 1
            continue
        bars, sign = views[setup.side]
        path = _path(setup, bars, sign, at, fill, spec)
        risk = sign * setup.stop - fill
        net_base, net_stress = _net(fill, path["exits"], base), _net(fill, path["exits"], stress)
        exit_ts = int(bars.close_ts[path["bar"]])
        trades.append(Trade(
            symbol=symbol, side=setup.side, setup_t0=setup.t0, entry_ts=entry_ts, exit_ts=exit_ts,
            fill=float(sign * fill), stop=setup.stop, risk=float(risk),
            exits=tuple((share, float(sign * price), reason) for share, price, reason in path["exits"]),
            r_base=float(net_base / risk), r_stress=float(net_stress / risk),
            bps_base=float(net_base / abs(fill) * 1e4), outcome=path["outcome"], truncated=path["truncated"],
            rsi_divergence=setup.rsi_divergence, volume_divergence=setup.volume_divergence))
        entries_by_day[day] = entries_by_day.get(day, 0) + 1
        closed.append((exit_ts, net_base < 0))
        busy_until = exit_ts
        counts["trades"] += 1
    return trades, counts


def _mean(values: Sequence[float]) -> float | None:
    return float(np.mean(values)) if len(values) else None


def describe(trades: Sequence[Trade]) -> dict[str, Any]:
    """Counts and means of a set of trades (no decision)."""
    r = [t.r_base for t in trades]
    return {"trades": len(trades), "mean_r": _mean(r), "median_r": float(np.median(r)) if r else None,
            "mean_r_stress": _mean([t.r_stress for t in trades]), "mean_bps": _mean([t.bps_base for t in trades]),
            "win_rate": float(np.mean([v > 0 for v in r])) if r else None,
            "outcomes": {o: sum(1 for t in trades if t.outcome == o) for o in sorted({t.outcome for t in trades})},
            "truncated": sum(1 for t in trades if t.truncated)}


def bootstrap_lower_bound(trades: Sequence[Trade], rule: Mapping[str, Any]) -> float | None:
    """One-sided lower bound of the mean return per trade, resampling the UTC days of entry with replacement
    (a day's trades stay together, across symbols)."""
    if not trades:
        return None
    boot = rule["bootstrap"]
    days = sorted({t.entry_ts // DAY_MS for t in trades})
    index = {d: i for i, d in enumerate(days)}
    total, count = np.zeros(len(days)), np.zeros(len(days))
    for t in trades:
        total[index[t.entry_ts // DAY_MS]] += t.r_base
        count[index[t.entry_ts // DAY_MS]] += 1
    rng = np.random.default_rng(int(boot["seed"]))
    means = np.empty(int(boot["draws"]))
    for start in range(0, len(means), 500):  # in chunks: draws x days indices at once is large
        picks = rng.integers(0, len(days), size=(min(500, len(means) - start), len(days)))
        means[start:start + len(picks)] = total[picks].sum(axis=1) / count[picks].sum(axis=1)
    return float(np.quantile(means, 1.0 - float(boot["one_sided_level"])))


def decide(trades: Sequence[Trade], rule: Mapping[str, Any]) -> dict[str, Any]:
    """The declared decision on the primary trades: enough trades, a lower bound above zero, and a positive
    mean at the stress cost. Anything else is NOT_ENTERED."""
    summary = describe(trades)
    lower = bootstrap_lower_bound(trades, rule)
    checks = {"enough_trades": len(trades) >= int(rule["min_trades"]),
              "lower_bound_above_zero": lower is not None and lower > 0,
              "stress_mean_above_zero": summary["mean_r_stress"] is not None and summary["mean_r_stress"] > 0}
    return {**summary, "bootstrap_lower_bound_r": lower, "checks": checks,
            "verdict": VERDICT_PASS if all(checks.values()) else VERDICT_NOT_ENTERED}


def trade_row(trade: Trade) -> dict[str, Any]:
    row = asdict(trade)
    row["exits"] = [{"share": s, "price": p, "reason": why} for s, p, why in trade.exits]
    return row
