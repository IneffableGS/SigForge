"""The trading book of S2-TSMOM-VT-1W (staged-capital ladder, tier 0 on demo; CHG-2026-11-032): the research rule's
signal and weights (``trend_following.target_weights``), sized to its volatility target with its own calibrated
risk multiplier, capped, exchange minimums applied, never an order."""
from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np
import pytest

from sigforge.application import trend_book as tb
from sigforge.layer2_factor.portfolio_risk import ex_ante_annual_vol
from sigforge.layer7_evolution.research import trend_following as tf

DAY = date(2026, 11, 9)


def _stamped(daily, days=140):
    out, price = {}, 100.0
    for k in range(days):
        d = DAY - timedelta(days=days - k)
        price = price * math.exp(daily[k]) if k else price
        out[f"{d.isoformat()}T00:00:00+00:00"] = price
    return out


def _book(seed=1):
    rng = np.random.default_rng(seed)
    return {"AUSDT": _stamped(rng.normal(0.004, 0.04, 140)), "BUSDT": _stamped(rng.normal(-0.004, 0.05, 140)),
            "CUSDT": _stamped(rng.normal(0.003, 0.03, 140))}


def test_the_book_follows_the_research_rule_and_meets_its_volatility_target():
    closes = _book()
    spec = tb.TrendSpec(equity_usdt=120.0, target_annual_vol=0.25, risk_multiplier=1.3, max_gross_usdt=240.0)
    book = tb.trend_notionals(["AUSDT", "BUSDT", "CUSDT"], closes, DAY, spec)
    iso = {s: {k[:10]: v for k, v in c.items()} for s, c in closes.items()}
    weights = tf.target_weights(iso, ["AUSDT", "BUSDT", "CUSDT"], DAY)
    assert {s: math.copysign(1, v) for s, v in book.items()} == {s: math.copysign(1, v) for s, v in weights.items()}
    key = lambda d: f"{d.isoformat()}T00:00:00+00:00"  # noqa: E731
    vol = ex_ante_annual_vol(book, closes, DAY, key=key)
    gross = sum(abs(v) for v in book.values())
    assert gross <= 240.0 + 1e-9
    if gross < 240.0 - 1e-6:
        assert vol * 1.3 == pytest.approx(0.25 * 120.0, rel=1e-6)


def test_excluded_symbols_and_positions_below_the_minimum_are_left_out():
    closes = _book()
    spec = tb.TrendSpec(equity_usdt=120.0, target_annual_vol=0.25, risk_multiplier=1.3, max_gross_usdt=240.0,
                        excluded=("AUSDT",))
    book = tb.trend_notionals(["AUSDT", "BUSDT", "CUSDT"], closes, DAY, spec, min_notional={"BUSDT": 1e9})
    assert "AUSDT" not in book and "BUSDT" not in book


def test_no_volatility_history_gives_an_empty_book_not_a_guess():
    short = {"AUSDT": _stamped([0.01] * 20, days=20)}
    spec = tb.TrendSpec(equity_usdt=120.0, target_annual_vol=0.25, risk_multiplier=1.3, max_gross_usdt=240.0)
    assert tb.trend_notionals(["AUSDT"], short, DAY, spec) == {}
