"""H-LOWVOL-1W (owner 2026-11-04): weekly risk-balanced low-volatility long-short on the crypto 20
index, forward from 2026-11-09, group-sequential under the research gate with Sharpe > 1.0."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS
from sigforge.layer7_evolution.research import low_vol_unit as lv
from sigforge.layer7_evolution.research.factor_screen import WEIGHTING_INVERSE_VOL, long_short_periods

SYMS = [f"{c * 3}/USDT" for c in "ABCDEFGHIJ"]


@pytest.fixture()
def panel(tmp_path):
    db = tmp_path / "panel.db"
    rng = np.random.default_rng(7)
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE factor_values (ts TEXT, exchange TEXT, symbol TEXT, factor_id TEXT, value REAL, tier TEXT)")
        conn.execute("CREATE TABLE forward_returns (ts TEXT, exchange TEXT, symbol TEXT, horizon TEXT, return_pct REAL)")
        start = lv.FORWARD_START - timedelta(days=20)
        for d in range(140):
            ts = (start + timedelta(days=d)).isoformat()
            for k, s in enumerate(SYMS):
                vol = 0.02 + 0.004 * k + 0.003 * rng.random()
                conn.execute("INSERT INTO factor_values VALUES (?, 'binance', ?, 'vol_28d', ?, 'core')", (ts, s, vol))
                conn.execute("INSERT INTO factor_values VALUES (?, 'binance', ?, 'ret_1d', ?, 'core')", (ts, s, 0.0))
                ret = rng.normal(0.001 * (5 - k) / 5, vol)
                conn.execute("INSERT INTO forward_returns VALUES (?, 'binance', ?, '1d', ?)", (ts, s, ret))
    return db


def test_frozen_design():
    assert (lv.UNIT_ID, lv.FACTOR_ID, lv.DIRECTION, lv.QUANTILE, lv.REBALANCE_EVERY) == (
        "H-LOWVOL-1W", "vol_28d", "short", 0.3, 7)
    assert lv.FORWARD_START == datetime(2026, 11, 9, tzinfo=timezone.utc) and lv.FORWARD_START.weekday() == 0
    assert lv.LOOKS == (90, 180, 270, 365) and lv.ONE_SIDED_ALPHA == 0.025


def test_periods_are_the_discovery_construction_from_the_forward_start(panel):
    periods = lv.build_periods(panel)
    factors, forwards = lv.load_panels(panel)
    post = {ts: v for ts, v in factors.items() if datetime.fromisoformat(ts) >= lv.FORWARD_START}
    rows, _ = long_short_periods(post, forwards, direction="short", quantile=0.3, rebalance_every=7,
                                 weighting=WEIGHTING_INVERSE_VOL, risk=post)
    assert len(periods) == len(rows) == 120
    assert periods[0].timestamp == int(lv.FORWARD_START.timestamp())
    for p, (ts, gross, turnover) in zip(periods, rows):
        assert p.timestamp == int(datetime.fromisoformat(ts).timestamp())
        assert p.gross_bps == pytest.approx(gross, rel=1e-12)
        assert p.net_bps == pytest.approx(gross - 2 * PRODUCTION_CONSERVATIVE_TCA_BPS * turnover, rel=1e-12)


def test_evaluate_reports_progress_without_statistics_before_the_first_look(panel):
    out = lv.evaluate(panel)
    assert out["unit_id"] == "H-LOWVOL-1W" and out["verdict"] == "CONTINUE" and out["next_look"] == 180
    assert "net_mean_bps" not in out or out.get("look") == 1


def test_target_weights_for_a_rebalance(panel):
    long_w, short_w = lv.target_weights(panel, lv.FORWARD_START.isoformat())
    assert long_w and short_w and set(long_w).isdisjoint(short_w)
    # risk balanced (measure.risk_balanced_leg_weights): the calm leg carries more notional for equal risk
    assert sum(long_w.values()) > sum(short_w.values()) > 0
    assert "AAA/USDT" in long_w and "JJJ/USDT" in short_w  # calmest held long, most volatile short
