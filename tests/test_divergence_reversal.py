"""The one-time divergence reversal test (CHG-2026-11-076): fills and exits on hand-made bars, the setups
against a slow reference written another way, no look-ahead, the decision rule, the minute bar download and the
one-shot script. Synthetic numbers only: nothing here is a result."""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import sqlite3
import zipfile
from contextlib import closing
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from sigforge.layer1_data.sources import vision_minute_klines as vm
from sigforge.layer7_evolution.research import divergence_reversal as dr
from sigforge.layer7_evolution.research import intraday_structure as ist

ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = ROOT / "config" / "research" / "studies" / "2026-11-13-divergence-reversal.json"
SPEC = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
COST = SPEC["costs_bps_per_side"]["base"] / 1e4
T0 = 1_700_000_100_000  # a five-minute boundary
MIN = ist.MINUTE_MS


def minutes(rows, start=T0) -> ist.Bars:
    """One-minute bars from (open, high, low, close) rows."""
    a = np.array(rows, dtype=float)
    return ist.Bars(start + np.arange(len(a)) * MIN, a[:, 0], a[:, 1], a[:, 2], a[:, 3], np.ones(len(a)), 1)


def short(**over) -> dr.Setup:
    base = dict(side=dr.SHORT, t0=T0, expires=T0 + 10 * MIN, extreme=100.0, trigger=98.0, stop=100.1, target_1=96.0,
                target_2=94.0, rsi_divergence=False, volume_divergence=False)
    return dr.Setup(**{**base, **over})


QUIET = (99.0, 99.2, 98.8, 99.0)  # a bar that touches nothing


# --- the entry -----------------------------------------------------------------------------------------------------

def test_the_entry_fills_at_the_trigger_or_at_the_open_of_a_bar_that_gapped_through_it():
    assert dr._entry(short(), minutes([QUIET, (99.0, 99.1, 97.9, 98.2)]), 1.0) == (1, 98.0)
    assert dr._entry(short(), minutes([QUIET, (97.5, 97.8, 97.0, 97.2)]), 1.0) == (1, 97.5)  # opened beyond it
    assert dr._entry(short(), minutes([(98.0, 98.4, 97.9, 98.1)]), 1.0) == (0, 98.0)  # already there at the start


def test_a_new_extreme_voids_the_order_and_an_unfilled_order_expires():
    assert dr._entry(short(), minutes([QUIET, (99.5, 100.05, 99.4, 99.9), (99.0, 99.1, 97.0, 97.5)]), 1.0) is None
    assert dr._entry(short(), minutes([QUIET] * 10 + [(99.0, 99.1, 97.9, 98.2)]), 1.0) is None  # after its validity
    assert dr._entry(short(expires=T0 + 11 * MIN), minutes([QUIET] * 10 + [(99.0, 99.1, 97.9, 98.2)]), 1.0) == (10, 98.0)
    late = short(t0=T0 + 2 * MIN)  # bars before the swing is confirmed do not count
    assert dr._entry(late, minutes([(99.0, 99.1, 97.9, 98.2), QUIET, QUIET, (99.0, 99.1, 97.9, 98.2)]), 1.0) == (3, 98.0)
    both = minutes([(99.0, 100.3, 97.9, 98.2)])  # trigger and stop in one bar: filled (and then stopped, below)
    assert dr._entry(short(), both, 1.0) == (0, 98.0)


def test_a_long_is_the_short_of_the_mirrored_bars():
    long = dr.Setup(dr.LONG, T0, T0 + 10 * MIN, extreme=100.0, trigger=102.0, stop=99.9, target_1=104.0, target_2=106.0,
                    rsi_divergence=False, volume_divergence=False)
    bars = minutes([(101.0, 101.2, 100.8, 101.0), (101.0, 102.3, 100.9, 102.1)])
    at, fill = dr._entry(long, ist.mirror(bars), -1.0)
    assert (at, -fill) == (1, 102.0)
    gapped = minutes([(101.0, 101.2, 100.8, 101.0), (102.6, 102.9, 102.4, 102.5)])
    assert -dr._entry(long, ist.mirror(gapped), -1.0)[1] == 102.6  # a buy stop that gapped: the worse price
    assert dr._entry(long, ist.mirror(minutes([(101.0, 101.2, 99.95, 100.5)])), -1.0) is None  # a new low first


# --- the exits ---------------------------------------------------------------------------------------------------------

ENTRY = (99.0, 99.1, 97.9, 98.2)
BREAKEVEN = 98.0 * (1 - COST) / (1 + COST)


def path(rows, setup=None):
    setup = setup or short()
    bars = minutes(rows)
    at, fill = dr._entry(setup, bars, 1.0)
    return dr._path(setup, bars, 1.0, at, fill, SPEC), fill


def test_the_stop_closes_everything_at_its_price_or_at_a_worse_open():
    result, _ = path([ENTRY, (98.5, 100.2, 98.4, 100.0)])
    assert result["exits"] == [(1.0, 100.1, "stop")] and result["outcome"] == "stop" and result["bar"] == 1
    result, _ = path([ENTRY, (100.5, 100.9, 100.4, 100.6)])
    assert result["exits"] == [(1.0, 100.5, "stop")]  # opened beyond the stop
    result, _ = path([(99.0, 100.3, 97.9, 98.2), QUIET])
    assert result["exits"] == [(1.0, 100.1, "stop")] and result["bar"] == 0  # the entry bar itself reached it
    result, _ = path([ENTRY, (98.0, 100.2, 95.0, 96.0)])
    assert result["outcome"] == "stop"  # stop and target inside one bar: the stop


def test_half_at_the_first_target_the_rest_at_the_second():
    result, _ = path([ENTRY, (97.5, 97.6, 95.9, 96.2), (96.0, 96.4, 93.9, 94.2)])
    assert result["exits"] == [(0.5, 96.0, "target_1"), (0.5, 94.0, "target_2")] and result["outcome"] == "target_2"
    result, _ = path([ENTRY, (97.0, 97.2, 93.5, 93.8)])  # both in one bar
    assert result["exits"] == [(0.5, 96.0, "target_1"), (0.5, 94.0, "target_2")]
    result, _ = path([ENTRY, (95.0, 95.2, 94.5, 94.8), (94.6, 94.9, 93.0, 93.2)])
    assert result["exits"][0] == (0.5, 95.0, "target_1")  # opened beyond the target: the better price


def test_after_the_first_target_the_stop_is_at_break_even():
    assert 97.8 < BREAKEVEN < 98.0
    result, _ = path([ENTRY, (97.5, 97.6, 95.9, 96.2), (96.2, 97.9, 96.1, 97.7)])
    assert result["exits"] == [(0.5, 96.0, "target_1"), (0.5, pytest.approx(BREAKEVEN), "breakeven")]
    assert result["outcome"] == "target_1_then_breakeven"
    result, _ = path([ENTRY, (97.5, 97.6, 95.9, 96.2), (98.4, 98.6, 98.3, 98.5)])
    assert result["exits"][1] == (0.5, 98.4, "breakeven")  # opened beyond it
    result, _ = path([ENTRY, (97.9, 97.95, 95.9, 96.2), QUIET])
    assert result["exits"][1] == (0.5, pytest.approx(BREAKEVEN), "breakeven") and result["bar"] == 1  # the same bar
    net = dr._net(98.0, [(0.5, BREAKEVEN, "breakeven")], COST) + 0.5 * COST * 98.0  # the half closed there nets zero
    assert net == pytest.approx(0.0, abs=1e-12)


def test_the_time_stop_closes_what_is_left_and_says_when_the_data_ended_first():
    hours = SPEC["exit"]["time_stop_hours"]
    calm = (98.0, 98.3, 97.5, 98.1)
    result, _ = path([ENTRY] + [calm] * (hours * 60 + 30))
    assert result["exits"] == [(1.0, 98.1, "time_stop")] and result["outcome"] == "time_stop"
    assert result["bar"] == hours * 60 and result["truncated"] is False
    result, _ = path([ENTRY] + [calm] * 20)
    assert result["exits"] == [(1.0, 98.1, "time_stop")] and result["truncated"] is True
    result, _ = path([ENTRY, (97.5, 97.6, 95.9, 96.2)] + [(96.0, 96.4, 95.5, 96.1)] * 30)
    assert result["exits"][-1] == (0.5, 96.1, "time_stop") and result["outcome"] == "target_1_then_time_stop"


def test_the_result_is_in_risk_units_net_of_both_sides_cost():
    exits = [(0.5, 96.0, "target_1"), (0.5, 94.0, "target_2")]
    net = dr._net(98.0, exits, COST)
    assert net == pytest.approx(0.5 * 2.0 + 0.5 * 4.0 - COST * 98.0 - COST * (0.5 * 96.0 + 0.5 * 94.0))
    stopped = dr._net(98.0, [(1.0, 100.1, "stop")], COST) / (100.1 - 98.0)
    assert stopped == pytest.approx(-1.0 - COST * (98.0 + 100.1) / 2.1)  # one risk unit and the costs
    mirrored = dr._net(-102.0, [(0.5, -104.0, "target_1"), (0.5, -106.0, "target_2")], COST)  # a long, mirrored
    assert mirrored == pytest.approx(0.5 * 2.0 + 0.5 * 4.0 - COST * 102.0 - COST * (0.5 * 104.0 + 0.5 * 106.0))


# --- one symbol: positions and the daily limits -----------------------------------------------------------------------

def day_bars(events: dict[int, tuple]) -> ist.Bars:
    """Two UTC days of quiet minutes with the given bars at the given minute offsets."""
    start = (T0 // ist.DAY_MS + 1) * ist.DAY_MS
    rows = [events.get(i, QUIET) for i in range(2 * 1440)]
    return minutes(rows, start)


def test_one_position_at_a_time_and_the_window_of_entries():
    bars = day_bars({10: ENTRY, 60: ENTRY, 200: (98.5, 100.2, 98.4, 100.0), 300: ENTRY, 301: (98.5, 100.2, 98.4, 100.0)})
    start = int(bars.ts[0])
    setups = [short(t0=start + m * MIN, expires=start + (m + 10) * MIN) for m in (5, 55, 295, 2000)]
    trades, counts = dr.simulate("TEST", bars, setups, SPEC, first_entry=start, last_entry=start + 1000 * MIN)
    assert [(t.entry_ts - start) // MIN for t in trades] == [10, 300]  # the second trigger came while in a position
    assert counts == {"setups": 4, "outside_window": 0, "void_or_expired": 1, "position_open": 1, "daily_limit": 0,
                      "trades": 2}
    first = trades[0]
    assert (first.fill, first.stop, first.outcome) == (98.0, 100.1, "stop") and first.exit_ts == start + 201 * MIN
    assert first.r_base == pytest.approx(-1.0 - COST * (98.0 + 100.1) / 2.1) and first.r_stress < first.r_base
    assert first.bps_base == pytest.approx((98.0 - 100.1 - COST * (98.0 + 100.1)) / 98.0 * 1e4)
    later, counts = dr.simulate("TEST", bars, setups, SPEC, first_entry=start + 100 * MIN, last_entry=start + 1000 * MIN)
    assert [(t.entry_ts - start) // MIN for t in later] == [300] and counts["outside_window"] == 2  # minutes 10 and 60


def test_the_day_stops_after_two_losing_trades_and_takes_three_entries_at_most():
    lose = (98.5, 100.2, 98.4, 100.0)
    events = {}
    for m in (10, 110, 210, 310):
        events[m], events[m + 1] = ENTRY, lose
    bars = day_bars(events)
    start = int(bars.ts[0])
    setups = [short(t0=start + (m - 5) * MIN, expires=start + (m + 5) * MIN) for m in (10, 110, 210, 310)]
    trades, counts = dr.simulate("TEST", bars, setups, SPEC, first_entry=start, last_entry=start + 2880 * MIN)
    assert len(trades) == 2 and counts["daily_limit"] == 2  # two losses: nothing more that day
    win = (97.0, 97.2, 93.5, 93.8)
    events = {}
    for m in (10, 110, 210, 310):
        events[m], events[m + 1] = ENTRY, win
    bars = day_bars(events)
    setups = [short(t0=start + (m - 5) * MIN, expires=start + (m + 5) * MIN) for m in (10, 110, 210, 310)]
    trades, counts = dr.simulate("TEST", bars, setups, SPEC, first_entry=start, last_entry=start + 2880 * MIN)
    assert len(trades) == 3 and counts["daily_limit"] == 1 and all(t.r_base > 0 for t in trades)
    next_day = [short(t0=start + (1440 + m) * MIN, expires=start + (1450 + m) * MIN) for m in (0,)]
    bars = day_bars({**events, 1445: ENTRY, 1446: win})
    trades, _ = dr.simulate("TEST", bars, setups + next_day, SPEC, first_entry=start, last_entry=start + 2880 * MIN)
    assert len(trades) == 4  # the limits are per UTC day


# --- the setups against a slow reference, and no look-ahead --------------------------------------------------------------

def random_minutes(days: int, seed: int) -> ist.Bars:
    rng = np.random.default_rng(seed)
    n = days * 1440
    close = 20000 * np.exp(np.cumsum(rng.normal(0, 0.0007, n)))
    close = np.round(close, 1)
    open_ = np.r_[close[:1], close[:-1]]
    high = np.round(np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.0003, n))), 1)
    low = np.round(np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.0003, n))), 1)
    start = (T0 // ist.DAY_MS) * ist.DAY_MS
    return ist.Bars(start + np.arange(n) * MIN, open_, high, low, close, np.exp(rng.normal(3, 0.6, n)), 1)


def slow_short_setups(m1: ist.Bars, tick: float) -> list[tuple]:
    """The short setups of the declared spec, written with pandas and plain loops over time stamps."""
    frame = pd.DataFrame({"open": m1.open, "high": m1.high, "low": m1.low, "close": m1.close, "volume": m1.volume},
                         index=pd.to_datetime(m1.ts, unit="ms", utc=True))
    how = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    five, hour, day = (frame.resample(rule).agg(how).dropna() for rule in ("5min", "60min", "1D"))
    macd = (five["close"].ewm(span=12, adjust=False).mean() - five["close"].ewm(span=26, adjust=False).mean()).to_numpy()
    high5, low5 = five["high"].to_numpy(), five["low"].to_numpy()

    def swings(values, k=3):
        return [j for j in range(k, len(values) - k)
                if values[j] > max(values[j - k:j]) and values[j] >= max(values[j + 1:j + k + 1])]

    true_range = [hour["high"].iloc[0] - hour["low"].iloc[0]]
    for i in range(1, len(hour)):
        prev = hour["close"].iloc[i - 1]
        true_range.append(max(hour["high"].iloc[i] - hour["low"].iloc[i], abs(hour["high"].iloc[i] - prev),
                              abs(hour["low"].iloc[i] - prev)))
    atr = [None] * len(hour)
    for i in range(13, len(hour)):
        atr[i] = sum(true_range[:14]) / 14 if i == 13 else (atr[i - 1] * 13 + true_range[i]) / 14
    hour_swings = swings(hour["high"].to_numpy())
    five_minutes, one_hour, one_day = pd.Timedelta(minutes=5), pd.Timedelta(hours=1), pd.Timedelta(days=1)
    out = []
    pivots = swings(high5)
    for i, j in zip(pivots[:-1], pivots[1:]):
        if i < 130 or not 6 <= j - i <= 48 or not high5[j] > high5[i] or not macd[j] < macd[i]:
            continue
        t0 = five.index[j + 3] + five_minutes
        done_hours = [n for n in range(len(hour)) if hour.index[n] + one_hour <= t0]
        if not done_hours or atr[done_hours[-1]] is None:
            continue
        today = t0.normalize()
        if day.index[0] > today - 20 * one_day:
            continue
        levels = [day["high"][(day.index >= today - 20 * one_day) & (day.index < today)].max()]
        if today - one_day in day.index:
            levels.append(day["high"][today - one_day])
        levels += [hour["high"].iloc[p] for p in hour_swings
                   if hour.index[p + 3] + one_hour <= t0 and hour.index[p] >= t0 - 10 * one_day]
        if not any(abs(high5[j] - level) <= 0.25 * atr[done_hours[-1]] for level in levels):
            continue
        leg_low = min(low5[i:j + 1])
        trigger, stop = high5[j] - 0.236 * (high5[j] - leg_low) - tick, high5[j] + tick
        since = five.index[j] - 5 * one_day
        if frame.index[0] > since:
            continue
        big_low = frame["low"][(frame.index >= since) & (frame.index < five.index[j] + five_minutes)].min()
        t1, t2 = high5[j] - 0.382 * (high5[j] - big_low), high5[j] - 0.66 * (high5[j] - big_low)
        if not t2 < t1 < trigger < high5[j]:
            continue
        out.append((int(t0.timestamp() * 1000), float(high5[j]), trigger, stop, t1, t2))
    return out


@pytest.fixture(scope="module")
def market():
    return random_minutes(45, seed=11)


def test_the_setups_are_the_ones_a_slow_reference_finds(market):
    fast = dr._short_setups(market, 0.1, SPEC)
    slow = slow_short_setups(market, 0.1)
    assert len(fast) >= 5 and len(fast) == len(slow)
    for got, want in zip(fast, slow):
        assert got[0] == want[0] and got[1] == got[0] + SPEC["entry"]["valid_minutes"] * MIN
        assert got[2:7] == pytest.approx(want[1:])
    for t0, _, extreme, trigger, stop, t1, t2, _, _ in fast:
        assert t0 % (5 * MIN) == 0 and t2 < t1 < trigger < extreme < stop and stop == pytest.approx(extreme + 0.1)


def test_both_sides_come_from_one_code_path(market):
    setups = dr.find_setups(market, 0.1, SPEC)
    sides = {s.side for s in setups}
    assert sides == {dr.SHORT, dr.LONG} and [s.t0 for s in setups] == sorted(s.t0 for s in setups)
    for s in setups:
        if s.side == dr.SHORT:
            assert s.target_2 < s.target_1 < s.trigger < s.extreme < s.stop
        else:
            assert s.target_2 > s.target_1 > s.trigger > s.extreme > s.stop
    flipped = dr.find_setups(ist.mirror(market), 0.1, SPEC)  # a market turned upside down: the sides swap
    key = lambda s: (s.t0, s.side)  # noqa: E731
    swapped = sorted((dr.Setup(dr.LONG if s.side == dr.SHORT else dr.SHORT, s.t0, s.expires, -s.extreme, -s.trigger,
                               -s.stop, -s.target_1, -s.target_2, s.rsi_divergence, s.volume_divergence)
                      for s in flipped), key=key)
    assert swapped == sorted(setups, key=key)
    same_side = [s for s in setups if s.side == dr.SHORT]
    for a, b in zip(same_side[:-1], same_side[1:]):
        assert a.expires == min(a.t0 + SPEC["entry"]["valid_minutes"] * MIN, b.t0)  # the newer one replaces it


def test_a_setup_never_reads_a_bar_after_its_own_start(market):
    full = dr.find_setups(market, 0.1, SPEC)
    for cut_day in (30, 38):
        cut = int(market.ts[0]) + cut_day * ist.DAY_MS
        keep = market.ts < cut
        part = dr.find_setups(ist.Bars(*(a[keep] for a in (market.ts, market.open, market.high, market.low,
                                                           market.close, market.volume)), 1), 0.1, SPEC)
        levels = lambda s: (s.side, s.t0, s.extreme, s.trigger, s.stop, s.target_1, s.target_2)  # noqa: E731
        assert [levels(s) for s in part] == [levels(s) for s in full if s.t0 <= cut]
        assert len(part) > 0


# --- the decision -----------------------------------------------------------------------------------------------------------

def trade(day: int, r: float, stress: float | None = None, symbol: str = "AAAUSDT") -> dr.Trade:
    ts = T0 + day * ist.DAY_MS
    return dr.Trade(symbol, dr.SHORT, ts, ts, ts + MIN, 100.0, 101.0, 1.0, ((1.0, 99.0, "stop"),), r,
                    r - 0.1 if stress is None else stress, r * 10, "stop", False, False, False)


def test_the_decision_needs_enough_trades_a_positive_lower_bound_and_a_positive_stress_mean():
    rule = SPEC["decision_rule"]
    rng = np.random.default_rng(3)
    good = [trade(d, float(r)) for d, r in enumerate(rng.normal(0.6, 1.0, 400))]
    decision = dr.decide(good, rule)
    assert decision["verdict"] == dr.VERDICT_PASS and all(decision["checks"].values())
    assert 0 < decision["bootstrap_lower_bound_r"] < decision["mean_r"]
    assert dr.decide(good, rule)["bootstrap_lower_bound_r"] == decision["bootstrap_lower_bound_r"]  # seeded
    few = dr.decide(good[:150], rule)
    assert few["verdict"] == dr.VERDICT_NOT_ENTERED and few["checks"] == {
        "enough_trades": False, "lower_bound_above_zero": True, "stress_mean_above_zero": True}
    noise = dr.decide([trade(d, float(r)) for d, r in enumerate(rng.normal(0.02, 1.0, 400))], rule)
    assert noise["verdict"] == dr.VERDICT_NOT_ENTERED and noise["checks"]["lower_bound_above_zero"] is False
    costly = dr.decide([trade(d, float(r), stress=float(r) - 1.0) for d, r in enumerate(rng.normal(0.6, 1.0, 400))], rule)
    assert costly["verdict"] == dr.VERDICT_NOT_ENTERED and costly["checks"]["stress_mean_above_zero"] is False
    nothing = dr.decide([], rule)
    assert nothing["verdict"] == dr.VERDICT_NOT_ENTERED and nothing["mean_r"] is None


def test_the_bootstrap_keeps_a_days_trades_together():
    rule = SPEC["decision_rule"]
    spread = [trade(d, 1.0 if d % 2 else -0.8) for d in range(300)]
    clustered = [trade(d // 10, 1.0 if (d // 10) % 2 else -0.8) for d in range(300)]  # ten trades a day, all alike
    assert dr.describe(spread)["mean_r"] == pytest.approx(dr.describe(clustered)["mean_r"])
    assert dr.bootstrap_lower_bound(clustered, rule) < dr.bootstrap_lower_bound(spread, rule)  # fewer independent days


# --- the minute bars and the one-shot script ----------------------------------------------------------------------------------

def _zip(rows, header=False) -> bytes:
    buffer = io.BytesIO()
    lines = [",".join(str(v) for v in r) for r in rows]
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("bars.csv", "\n".join((["open_time,open,high,low,close,volume,close_time,quote_volume"] if header else [])
                                         + lines) + "\n")
    return buffer.getvalue()


def test_a_minute_file_is_parsed_and_a_malformed_bar_is_left_out():
    good = (T0, 100.0, 101.0, 99.0, 100.5, 3.0, T0 + 59_999, 300.0, 5, 1.0, 100.0, 0)
    rows = vm.parse_klines_1m(_zip([good, (T0 + MIN, 100.5, 100.4, 99.0, 100.0, 1.0, 0, 100.0)], header=True), "AAAUSDT")
    assert rows[0] == ("AAAUSDT", T0, 100.0, 101.0, 99.0, 100.5, 3.0, 300.0) and len(rows) == 2
    assert vm.well_formed(rows[0]) and not vm.well_formed(rows[1])  # a high under the open
    assert not vm.well_formed(("AAAUSDT", T0 + 1, 100.0, 101.0, 99.0, 100.5, 3.0, 300.0))  # not on a minute
    micro = vm.parse_klines_1m(_zip([(T0 * 1000, 1, 2, 0.5, 1.5, 1, 0, 1)]), "AAAUSDT")
    assert micro[0][1] == T0  # a file in microseconds
    assert vm.months("2020-12-01", "2021-02-28") == ["2020-12", "2021-01", "2021-02"]


def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "research" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _store(data_dir: Path, bars_by_symbol: dict[str, ist.Bars]) -> None:
    path = data_dir / "research" / "studies" / vm.STORE
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.executescript(vm.SCHEMA)
        for symbol, b in bars_by_symbol.items():
            conn.executemany("INSERT INTO klines_1m VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [
                (symbol, int(t), float(o), float(h), float(low), float(c), float(v), float(v * c))
                for t, o, h, low, c, v in zip(b.ts, b.open, b.high, b.low, b.close, b.volume)])


def _study_spec(tmp_path: Path, market: ist.Bars) -> Path:
    first = pd.Timestamp(int(market.ts[0]), unit="ms", tz="UTC")
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    spec["data"].update(
        warmup_start=first.date().isoformat(),
        primary={"symbols": ["AAAUSDT", "BBBUSDT"], "first_entry": (first + pd.Timedelta(days=25)).date().isoformat(),
                 "last_entry": (first + pd.Timedelta(days=44)).date().isoformat()},
        descriptive={"symbols": ["CCCUSDT"], "first_entry": (first + pd.Timedelta(days=25)).date().isoformat(),
                     "last_entry": (first + pd.Timedelta(days=44)).date().isoformat(), "note": "synthetic"},
        tick_size={"AAAUSDT": 0.1, "BBBUSDT": 0.1, "CCCUSDT": 0.1})
    path = tmp_path / "spec.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    return path


def test_the_script_runs_once_writes_the_decision_and_refuses_a_second_run(tmp_path, market, capsys):
    holdout = _script("divergence_reversal_holdout")
    data_dir = tmp_path / "data"
    _store(data_dir, {"AAAUSDT": market, "BBBUSDT": random_minutes(45, seed=12), "CCCUSDT": random_minutes(45, seed=13)})
    spec_path = _study_spec(tmp_path, market)
    studies = data_dir / "research" / "studies"
    assert holdout.main(["--spec", str(spec_path), "--data-dir", str(data_dir), "--count-only"]) == 0
    counted = json.loads(capsys.readouterr().out)
    assert counted["primary"]["AAAUSDT"]["setups"] > 0 and counted["primary"]["AAAUSDT"]["minutes_missing"] == 0
    assert sorted(p.name for p in studies.iterdir()) == [vm.STORE]  # counting writes nothing

    assert holdout.main(["--spec", str(spec_path), "--data-dir", str(data_dir)]) == 0
    result = json.loads((studies / "study-divrev-1m_result.json").read_text(encoding="utf-8"))
    decision = result["primary"]["decision"]
    assert result["verdict"] == decision["verdict"] == dr.VERDICT_NOT_ENTERED  # random walks, and far under 200 trades
    assert decision["checks"]["enough_trades"] is False and decision["trades"] > 0
    assert result["spec_sha256"] == hashlib.sha256(spec_path.read_bytes()).hexdigest()
    assert set(result["locked_files"]) == set(SPEC["locked_files"])
    assert all((ROOT / rel).is_file() for rel in SPEC["locked_files"])
    rows = [json.loads(line) for line in (studies / "study-divrev-1m_trades.jsonl").read_text(encoding="utf-8").splitlines()]
    primary = [r for r in rows if r["group"] == "primary"]
    assert len(primary) == decision["trades"] and {r["symbol"] for r in primary} <= {"AAAUSDT", "BBBUSDT"}
    assert decision["mean_r"] == pytest.approx(np.mean([r["r_base"] for r in primary]))
    assert all(r["risk"] > 0 and abs(sum(e["share"] for e in r["exits"]) - 1.0) < 1e-12 for r in rows)
    symbols = result["primary"]["symbols"]
    assert sum(symbols[s]["trades"] for s in symbols) == decision["trades"]
    assert result["descriptive"]["symbols"]["CCCUSDT"]["setups"] >= 0 and "CCCUSDT" not in symbols

    before = (studies / "study-divrev-1m_result.json").read_bytes()
    assert holdout.main(["--spec", str(spec_path), "--data-dir", str(data_dir)]) == 2  # one shot
    assert "REFUSED" in capsys.readouterr().out and (studies / "study-divrev-1m_result.json").read_bytes() == before


class FakeVision:
    def __init__(self, files: dict[str, bytes]) -> None:
        self.files, self.calls = files, []

    def __call__(self, url: str) -> tuple[int, bytes]:
        self.calls.append(url)
        if url.endswith(".CHECKSUM"):
            body = self.files.get(url[:-9])
            return (200, f"{hashlib.sha256(body).hexdigest()}  file.zip".encode()) if body is not None else (404, b"")
        body = self.files.get(url)
        return (200, body) if body is not None else (404, b"")


def test_the_download_stores_the_named_contracts_once_and_records_what_does_not_exist(tmp_path):
    download = _script("download_minute_klines")
    spec = {"data": {"warmup_start": "2020-12-01",
                     "primary": {"symbols": ["AAAUSDT"], "first_entry": "2021-01-01", "last_entry": "2021-01-31"},
                     "descriptive": {"symbols": ["CCCUSDT"], "first_entry": "2021-01-05", "last_entry": "2021-01-31"}}}
    assert download.wanted(spec) == {"AAAUSDT": ["2020-12", "2021-01"], "CCCUSDT": ["2021-01"]}
    base = "https://data.binance.vision/data/futures/um/monthly/klines"
    row = lambda i: (T0 + i * MIN, 100, 101, 99, 100.5, 3, 0, 300)  # noqa: E731
    vision = FakeVision({f"{base}/AAAUSDT/1m/AAAUSDT-1m-2021-01.zip": _zip([row(0), row(1), (T0 + 2 * MIN, 5, 4, 3, 2, 1, 0, 1)]),
                         f"{base}/CCCUSDT/1m/CCCUSDT-1m-2021-01.zip": _zip([row(0)])})
    report = download.run(tmp_path, spec, workers=2, get=vision)
    assert report["errors"] == 0 and report["missing"] == 1  # AAAUSDT has no December file
    assert report["symbols"]["AAAUSDT"]["bars"] == 2 and report["symbols"]["AAAUSDT"]["malformed_left_out"] == 1
    assert report["symbols"]["CCCUSDT"]["bars"] == 1
    asked = len(vision.calls)
    again = download.run(tmp_path, spec, workers=2, get=vision)
    assert again["asked"] == 0 and len(vision.calls) == asked  # nothing is asked twice
