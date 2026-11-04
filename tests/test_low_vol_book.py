"""The H-LOWVOL-1W trading book (paper account, demo and the 120 USDT experimental live; owner 2026-11-04):
today's legs from closes before today - equal to the frozen unit's weights - sized at 2x of 120 USDT."""
from __future__ import annotations

import math
import sqlite3
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest

from sigforge.application.low_vol_book import (
    BOOK,
    BookSpec,
    book_notionals,
    target_legs,
    vol_28d_at,
)
from sigforge.layer2_factor.pit_price_panel import build_pit_price_factors
from sigforge.layer7_evolution.research import low_vol_unit as lv

SYMS = [f"{c * 3}USDT" for c in "ABCDEFGHIJ"]
DAY = date(2026, 11, 9)


def _closes():
    rng = np.random.default_rng(11)
    out = {}
    for k, s in enumerate(SYMS):
        price, series = 100.0, {}
        for i in range(60):
            d = datetime(2026, 9, 20, tzinfo=timezone.utc) + timedelta(days=i)
            price *= math.exp(rng.normal(0, 0.01 + 0.004 * k))
            series[d.isoformat()] = price
        out[s] = series
    return out


def test_book_parameters_are_the_approved_ones():
    assert (BOOK.equity_usdt, BOOK.gross_leverage, BOOK.symbol_leverage) == (120.0, 2.0, 3)
    assert "BTCUSDT" in BOOK.excluded and BOOK.default_min_notional_usdt == 5.0


def test_todays_legs_equal_the_frozen_unit_s_weights(tmp_path):
    closes = _closes()
    members = {"2026-11": SYMS, "2026-10": SYMS, "2026-09": SYMS}
    vols = {s: vol_28d_at(closes[s], DAY) for s in SYMS}
    factors, _ = build_pit_price_factors(members, closes, start="2026-11-09T00:00:00+00:00",
                                         end="2026-11-09T00:00:00+00:00")
    for s in SYMS:
        assert vols[s] == pytest.approx(factors["vol_28d"]["2026-11-09T00:00:00+00:00"][s], rel=1e-12)
    db = tmp_path / "panel.db"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE factor_values (ts TEXT, exchange TEXT, symbol TEXT, factor_id TEXT, value REAL, tier TEXT)")
        conn.execute("CREATE TABLE forward_returns (ts TEXT, exchange TEXT, symbol TEXT, horizon TEXT, return_pct REAL)")
        for s, v in vols.items():
            conn.execute("INSERT INTO factor_values VALUES ('2026-11-09T00:00:00+00:00', 'b', ?, 'vol_28d', ?, 'c')", (s, v))
    assert target_legs(SYMS, closes, DAY) == lv.target_weights(db, "2026-11-09T00:00:00+00:00")


def test_book_notionals_scale_to_2x_equity_and_drop_excluded_and_small_positions():
    legs = ({"AAAUSDT": 0.6, "BTCUSDT": 0.5, "BBBUSDT": 0.24}, {"JJJUSDT": 0.4, "III/USDT": 0.26})
    spec = BookSpec()
    out = book_notionals(legs, spec, min_notional={"BBBUSDT": 50.0})
    assert "BTCUSDT" not in out and "BBBUSDT" not in out  # excluded; below its minimum
    assert out["AAAUSDT"] > 0 and out["JJJUSDT"] < 0 and out["IIIUSDT"] < 0  # symbols normalized
    gross_kept = sum(abs(v) for v in out.values())
    assert gross_kept <= spec.equity_usdt * spec.gross_leverage + 1e-9
    total = 0.6 + 0.24 + 0.4 + 0.26  # BTC removed before scaling, the rest rescaled to 240
    assert out["AAAUSDT"] == pytest.approx(240 * 0.6 / total)
