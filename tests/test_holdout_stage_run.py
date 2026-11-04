"""Holdout stage runner (two-stage batch 1, CHG-2026-11-015): evaluates once, only with an intact
lock, the frozen index, unused windows and adequate data; the result is written once."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sqlite3
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pytest

from sigforge.layer1_data.sources.binance_vision import VisionStore
from sigforge.layer7_evolution.research.holdout_units import HoldoutUnit

ROOT = Path(__file__).resolve().parents[1]
SYMS = [f"{c * 3}USDT" for c in "ABCDEFG"]
FIRST = date(2022, 1, 1)
DAYS = 140


def _script():
    spec = importlib.util.spec_from_file_location("holdout_stage_run", ROOT / "scripts/research/holdout_stage_run.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def env(tmp_path, monkeypatch):
    data = tmp_path / "data"
    hold = data / "research" / "holdout"
    hold.mkdir(parents=True)
    VisionStore(hold / "vision.db")
    rows = []
    for k, s in enumerate(SYMS):
        t0 = int((FIRST - date(1970, 1, 1)).days) * 86_400_000
        rows += [(s, t, 100.0, 1e6, 1.0, 1.0, 1.0, 0.8 + 0.05 * k + 0.01 * ((t // 86_400_000) % 3))
                 for t in range(t0, t0 + DAYS * 86_400_000, 300_000)]
    with sqlite3.connect(hold / "vision.db") as conn:
        conn.executemany("INSERT INTO metrics_5m VALUES (?,?,?,?,?,?,?,?)", rows)
    with sqlite3.connect(hold / "funding.db") as conn:
        conn.execute("CREATE TABLE funding_rates (symbol TEXT, funding_time INTEGER, payload TEXT)")
        conn.execute("CREATE TABLE files (kind TEXT, symbol TEXT, period TEXT, sha256 TEXT, rows INTEGER)")
    with sqlite3.connect(hold / "perp_daily.db") as conn:
        conn.execute("CREATE TABLE daily_bars (symbol TEXT, day TEXT, close REAL, quote_volume REAL)")
        conn.execute("CREATE TABLE files (kind TEXT, symbol TEXT, period TEXT, sha256 TEXT, rows INTEGER)")
        conn.execute("INSERT INTO files VALUES ('klines', 'AAAUSDT', '2022-01', 'ab', 31)")
        for k, s in enumerate(SYMS):
            for i in range(DAYS):
                conn.execute("INSERT INTO daily_bars VALUES (?,?,?,?)",
                             (s, (FIRST + timedelta(days=i)).isoformat(), 100.0 + i * (k - 3) * 0.1 + (i % 5), 1e6))
    months = sorted({(FIRST + timedelta(days=i)).strftime("%Y-%m") for i in range(DAYS)})
    index = {"contract": "holdout_perp_index20_v1", "fingerprint": "f" * 64,
             "months": [{"month": m, "members": SYMS} for m in months]}
    (hold / "index_history.json").write_text(json.dumps(index), encoding="utf-8")
    tracked = tmp_path / "frozen.txt"
    tracked.write_text("frozen\n", encoding="utf-8")
    module = _script()
    lock = tmp_path / "lock.json"
    lock.write_text(json.dumps({"index_fingerprint": "f" * 64, "data_fingerprints": module.data_fingerprints(hold),
                                "files": {"frozen.txt": hashlib.sha256(b"frozen\n").hexdigest()}}), encoding="utf-8")
    units = (HoldoutUnit(unit_id="TEST-TAKER-1D", factor_id="vis_taker_ratio", window_hours=24, direction="long",
                         rebalance_every=1, quantile=0.3, families=("derivative_metrics",),
                         segments=((FIRST + timedelta(days=3), FIRST + timedelta(days=DAYS - 2)),),
                         signal_lookback_days=1, excluded_symbols=(), rationale="test"),)
    monkeypatch.setattr(module, "HOLDOUT_UNITS", units)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    out = tmp_path / "result.json"
    return module, ["--data-dir", str(data), "--lock", str(lock), "--out", str(out)], out, tracked, lock


def test_evaluates_once_and_never_overwrites(env):
    module, argv, out, _, _ = env
    assert module.main(argv) == 0
    first = out.read_bytes()
    body = json.loads(first)
    assert body["units"]["TEST-TAKER-1D"]["verdict"] in ("ADVANCE", "FAIL", "EVIDENCE MISSING")
    assert body["units"]["TEST-TAKER-1D"]["coverage"]["scorable_days"] > 0
    assert module.main(argv) == 0
    assert out.read_bytes() == first


def test_changed_locked_file_refuses(env):
    module, argv, out, tracked, _ = env
    tracked.write_text("edited\n", encoding="utf-8")
    assert module.main(argv) == 2 and not out.exists()


def test_index_other_than_the_frozen_one_refuses(env):
    module, argv, out, _, lock = env
    body = json.loads(lock.read_text(encoding="utf-8"))
    lock.write_text(json.dumps({**body, "index_fingerprint": "0" * 64}), encoding="utf-8")
    assert module.main(argv) == 2 and not out.exists()


def test_used_window_refuses(env, monkeypatch):
    module, argv, out, _, _ = env
    unit = replace(module.HOLDOUT_UNITS[0], families=("orderflow",),
                   segments=((date(2023, 6, 1), date(2023, 7, 1)),))
    monkeypatch.setattr(module, "HOLDOUT_UNITS", (unit,))
    assert module.main(argv) == 2 and not out.exists()


def test_thin_data_is_not_evaluated(env, monkeypatch):
    module, argv, out, _, _ = env
    unit = replace(module.HOLDOUT_UNITS[0], segments=((FIRST + timedelta(days=3), FIRST + timedelta(days=400)),))
    monkeypatch.setattr(module, "HOLDOUT_UNITS", (unit,))
    assert module.main(argv) == 2 and not out.exists()


def test_data_changed_after_the_lock_refuses(env):
    module, argv, out, _, _ = env
    db = Path(argv[1]) / "research" / "holdout" / "perp_daily.db"
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE files SET sha256 = 'cd'")
    assert module.main(argv) == 2 and not out.exists()


def test_fingerprints_option_prints_and_evaluates_nothing(env, capsys):
    module, argv, out, _, _ = env
    assert module.main([*argv, "--fingerprints"]) == 0 and not out.exists()
    printed = json.loads(capsys.readouterr().out)
    assert set(printed) == {"index_fingerprint", "data_fingerprints"}
    assert set(printed["data_fingerprints"]) == {"perp_daily.db", "funding.db", "vision.db"}
