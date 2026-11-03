"""OI-12: point-in-time derivative inputs for the long-history extended evaluation."""

import importlib.util
from pathlib import Path

from sigforge.layer1_data.models import OHLCVBar

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "research" / "l2_long_history_eval.py"
H = 3_600_000
T0 = 1_792_800_000_000


def _load():
    spec = importlib.util.spec_from_file_location("l2_long_history_eval_under_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _bars(n):
    return [OHLCVBar(timestamp=T0 + i * H, open=1, high=1, low=1, close=1, volume=1) for i in range(n)]


def test_alignment_uses_only_points_published_before_the_bar_close():
    mod = _load()
    bars = _bars(3)  # closes at T0+1h, T0+2h, T0+3h
    oi = [(T0 + H - 600_000, 10.0), (T0 + H - 60_000, 11.0), (T0 + 2 * H - 300_000, 12.0)]
    # bar 0 closes T0+1h: 11.0 (ts T0+1h-60s) is newer than close-5min, so 10.0 is used
    assert mod.align_point_in_time(bars, oi, margin_ms=300_000) == [10.0, 12.0, 12.0]
    assert mod.align_point_in_time(bars, oi, margin_ms=0) == [11.0, 12.0, 12.0]
    assert mod.align_point_in_time(bars, [(T0 + 5 * H, 1.0)], margin_ms=0) == [None, None, None]


def test_bars_before_the_first_oi_row_are_dropped_not_backfilled(tmp_path, monkeypatch):
    import sqlite3

    mod = _load()
    db = tmp_path / "vision.db"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE metrics_5m (symbol TEXT, ts_ms INTEGER, sum_open_interest REAL)")
        conn.execute("INSERT INTO metrics_5m VALUES ('BTCUSDT', ?, 5.0)", (T0 + 2 * H - 600_000,))
    monkeypatch.setattr(mod, "fetch_funding", lambda s, a, b: [(T0 - H, 0.0001)])
    bars, funding, oi = mod.derivative_inputs("BTC/USDT", _bars(4), db)
    assert [b.timestamp for b in bars] == [T0 + H, T0 + 2 * H, T0 + 3 * H]
    assert oi == [5.0, 5.0, 5.0] and funding == [0.0001] * 3
