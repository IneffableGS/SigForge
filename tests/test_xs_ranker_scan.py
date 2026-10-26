"""Exploratory cross-sectional ranker scan (scripts/research/l2_xs_ranker_scan.py)."""

import importlib.util
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "research" / "l2_xs_ranker_scan.py"


def _load():
    spec = importlib.util.spec_from_file_location("l2_xs_ranker_scan_under_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _panel(path: Path, *, days: int, signal_sign: float) -> None:
    rng = np.random.default_rng(0)
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE factor_values (ts TEXT, exchange TEXT, symbol TEXT, factor_id TEXT, value REAL, tier TEXT);
        CREATE TABLE forward_returns (ts TEXT, exchange TEXT, symbol TEXT, horizon TEXT, return_pct REAL);
    """)
    t0 = datetime(2025, 1, 1, tzinfo=timezone.utc)
    for d in range(days):
        ts = (t0 + timedelta(days=d)).isoformat()
        for i in range(10):
            f = rng.normal()
            fwd = signal_sign * 0.01 * f + 0.001 * rng.normal()
            conn.execute("INSERT INTO factor_values VALUES (?, 'binance', ?, 'ret_1d', ?, 'x')", (ts, f"S{i}", f))
            conn.execute("INSERT INTO factor_values VALUES (?, 'binance', ?, 'vol_6d', ?, 'x')",
                         (ts, f"S{i}", rng.normal()))
            conn.execute("INSERT INTO forward_returns VALUES (?, 'binance', ?, '1d', ?)", (ts, f"S{i}", fwd))
    conn.commit()
    conn.close()


def test_the_ranker_learns_a_planted_cross_sectional_signal(tmp_path, monkeypatch):
    mod = _load()
    (tmp_path / "panels_v2").mkdir()
    _panel(tmp_path / "panels_v2" / "factor_panel_v2_1d.db", days=200, signal_sign=-1.0)  # reversal
    monkeypatch.setattr(mod, "WARMUP_DAYS", 60)
    out = mod.scan_panel(tmp_path, "1d")
    assert out["oos_from"] == "2025-03-02T00:00:00+00:00"
    assert out["ranker"]["n_periods"] == 140
    assert out["ranker"]["gross_bps"] > 50 and out["ranker"]["ic_mean"] > 0.5
    assert out["coefficients"][0]["ret_1d"] < 0  # learned the sign from the past only
    # the reversal baseline is the same signal here
    assert out["baseline_reversal"]["gross_bps"] > 50


def test_long_short_needs_two_full_legs():
    import pandas as pd

    mod = _load()
    s = pd.Series([0.1, 0.2, 0.3], index=["A", "B", "C"])
    fwd = pd.Series([0.01, 0.02, 0.03], index=["A", "B", "C"])
    gross, long_, short = mod.long_short(s, fwd)
    assert long_ == {"C"} and short == {"A"} and abs(gross - 0.02) < 1e-12
    assert mod.long_short(s.iloc[:1], fwd.iloc[:1]) is None
