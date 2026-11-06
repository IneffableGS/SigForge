"""S3 funding carry (staged-capital ladder, CHG-2026-11-034): short the contracts with the highest 7-day funding,
long the lowest, risk-balanced legs at gross 1, weekly; the return includes the funding the book receives or pays."""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest

from sigforge.layer7_evolution.research import funding_carry as fc

MONDAY = date(2026, 6, 1)


def _ms(d: date, hour: int = 0) -> int:
    return int(datetime(d.year, d.month, d.day, hour, tzinfo=timezone.utc).timestamp() * 1000)


def _closes(seed: int, days: int = 60, end: date = MONDAY + timedelta(days=6)):
    rng = np.random.default_rng(seed)
    price, out = 100.0, {}
    for k in range(days):
        d = end - timedelta(days=days - 1 - k)
        price = price * math.exp(rng.normal(0, 0.03)) if k else price
        out[d.isoformat()] = price
    return out


def _funding(rate: float, start: date, days: int):
    return [(_ms(start + timedelta(days=i), h), rate) for i in range(days) for h in (0, 8, 16)]


def test_the_book_is_short_high_funding_and_long_low_funding_and_collects_the_carry():
    syms = [f"S{i}USDT" for i in range(10)]
    closes = {s: _closes(i) for i, s in enumerate(syms)}
    start = MONDAY - timedelta(days=10)
    funding = {s: _funding(0.0001 * i, start, 20) for i, s in enumerate(syms)}  # S9 pays the most
    [week] = fc.weekly_periods({"2026-06": syms}, closes, funding, start=MONDAY, end=MONDAY, cost_bps_per_side=8.5)
    w = week["weights"]
    assert w["S9USDT"] < 0 < w["S0USDT"] and sum(abs(v) for v in w.values()) == pytest.approx(1.0)
    lo, hi = _ms(MONDAY), _ms(MONDAY + timedelta(days=7))
    carry = -sum(v * sum(r for t, r in funding[s] if lo <= t < hi) for s, v in w.items())
    assert week["funding"] == pytest.approx(carry) and week["funding"] > 0  # the short pays-high leg collects
    assert week["net"] == pytest.approx(week["gross"] + week["funding"] - week["cost"])


def test_excluded_symbols_never_enter_and_too_few_symbols_hold_nothing():
    syms = [f"S{i}USDT" for i in range(10)]
    closes = {s: _closes(i) for i, s in enumerate(syms)}
    funding = {s: _funding(0.0001 * i, MONDAY - timedelta(days=10), 20) for i, s in enumerate(syms)}
    [week] = fc.weekly_periods({"2026-06": syms}, closes, funding, start=MONDAY, end=MONDAY, cost_bps_per_side=8.5,
                               excluded={"S9USDT", "S0USDT"})
    assert not {"S9USDT", "S0USDT"} & set(week["weights"])
    [thin] = fc.weekly_periods({"2026-06": syms[:4]}, closes, funding, start=MONDAY, end=MONDAY, cost_bps_per_side=8.5)
    assert thin["weights"] == {} and thin["net"] == 0.0


def test_the_block_bootstrap_p_value_of_a_positive_mean():
    rng = np.random.default_rng(3)
    strong = list(rng.normal(0.01, 0.02, 200))
    noise = list(rng.normal(0.0, 0.02, 200))
    assert fc.bootstrap_p_positive(strong, block=4, n_boot=2000, seed=1) < 0.01
    assert 0.2 < fc.bootstrap_p_positive(noise, block=4, n_boot=2000, seed=1) < 0.9
    assert fc.bootstrap_p_positive(strong, block=4, n_boot=500, seed=1) == fc.bootstrap_p_positive(
        strong, block=4, n_boot=500, seed=1)  # seeded, reproducible


def test_the_same_book_can_rank_on_the_open_interest_change():
    syms = [f"S{i}USDT" for i in range(10)]
    closes = {s: _closes(i) for i, s in enumerate(syms)}
    metrics = {}
    for i, s in enumerate(syms):  # D-8 .. D-1 open interest growing faster for the higher index
        metrics[s] = {(MONDAY - timedelta(days=k)).isoformat(): (100.0 * (1 + 0.02 * i) ** (8 - k), None, None, None)
                      for k in range(1, 9)}
    [week] = fc.weekly_periods({"2026-06": syms}, closes, {}, start=MONDAY, end=MONDAY, cost_bps_per_side=8.5,
                               factor="oi_chg_7d", metrics=metrics)
    w = week["weights"]
    assert w["S9USDT"] < 0 < w["S0USDT"]  # the most leverage built up is shorted
