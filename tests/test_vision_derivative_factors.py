"""Exploratory Data Vision derivative factors (HG-EVOLVE-1103 D2): point-in-time by construction."""

from __future__ import annotations

import json
import math
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from sigforge.layer2_factor.vision_derivative_factors import (
    AVAILABILITY_LAG_MS,
    FACTOR_IDS,
    build_vision_factors,
)

TS = datetime(2026, 6, 1, 12, tzinfo=timezone.utc)
STEP = 300_000  # 5 min


def _seed(tmp: Path, *, future_value: float) -> tuple[Path, Path]:
    vision, deriv = tmp / "vision.db", tmp / "derivatives_history.db"
    with sqlite3.connect(vision) as conn:
        conn.execute("CREATE TABLE metrics_5m (symbol TEXT, ts_ms INTEGER, sum_open_interest REAL, "
                     "sum_open_interest_value REAL, count_toptrader_long_short_ratio REAL, "
                     "sum_toptrader_long_short_ratio REAL, count_long_short_ratio REAL, "
                     "sum_taker_long_short_vol_ratio REAL)")
        t_end = int(TS.timestamp() * 1000)
        for i in range(-30 * 12, 12):  # 30 hours before TS to 1 hour after
            t = t_end + i * STEP
            known = t <= t_end - AVAILABILITY_LAG_MS
            v = 1.0 + 0.001 * i if known else future_value
            conn.execute("INSERT INTO metrics_5m VALUES (?,?,?,?,?,?,?,?)",
                         ("BTCUSDT", t, 100 * v, None, v, 1.5 * v, 2.0 * v, v))
    with sqlite3.connect(deriv) as conn:
        conn.execute("CREATE TABLE funding_rates (symbol TEXT, funding_time INTEGER, payload TEXT)")
        for hours, rate in ((-16, 0.0001), (-8, 0.0002), (0, 0.9)):  # the 0 h settlement is not known at TS
            t = int((TS + timedelta(hours=hours)).timestamp() * 1000)
            conn.execute("INSERT INTO funding_rates VALUES (?,?,?)",
                         ("BTCUSDT", t + 1, json.dumps({"fundingRate": str(rate)})))
    return vision, deriv


def test_factors_do_not_change_when_unknown_data_is_replaced(tmp_path: Path) -> None:
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(), b.mkdir()
    one = build_vision_factors(*_seed(a, future_value=1.0), timestamps=[TS.isoformat()], window_hours=4,
                               symbols=["BTC/USDT"])
    two = build_vision_factors(*_seed(b, future_value=50.0), timestamps=[TS.isoformat()], window_hours=4,
                               symbols=["BTC/USDT"])
    assert set(one) == set(FACTOR_IDS)
    for fid in FACTOR_IDS:
        assert one[fid][TS.isoformat()]["BTC/USDT"] == pytest.approx(two[fid][TS.isoformat()]["BTC/USDT"])


def test_factor_definitions(tmp_path: Path) -> None:
    vision, deriv = _seed(tmp_path, future_value=1.0)
    out = build_vision_factors(vision, deriv, timestamps=[TS.isoformat()], window_hours=4, symbols=["BTC/USDT"])
    ts = TS.isoformat()
    last = 1.0 + 0.001 * (-AVAILABILITY_LAG_MS // STEP)  # newest known row
    assert out["vis_top_position_ratio"][ts]["BTC/USDT"] == pytest.approx(1.5 * last)
    assert out["vis_global_account_ratio"][ts]["BTC/USDT"] == pytest.approx(2.0 * last)
    assert out["vis_funding"][ts]["BTC/USDT"] == pytest.approx(0.0002)  # last settled before TS
    assert out["vis_funding_7d"][ts]["BTC/USDT"] == pytest.approx(0.0003)  # -16 h + -8 h, not the 0 h one
    first = 1.0 + 0.001 * (-4 * 12)  # the window starts 4 h before TS
    assert out["vis_oi_change"][ts]["BTC/USDT"] == pytest.approx(math.log(last / first))
    assert out["vis_taker_ratio"][ts]["BTC/USDT"] == pytest.approx(math.log(0.975))  # mean of i = -48 .. -2
