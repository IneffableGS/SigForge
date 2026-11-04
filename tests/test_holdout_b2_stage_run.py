"""Batch-2 holdout runner (HO-TAKER-4H): evaluates once, only with an intact lock, the locked
data files, unused windows and adequate coverage; the result is written once."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from sigforge.layer7_evolution.research import holdout_taker_4h as ho

ROOT = Path(__file__).resolve().parents[1]
SYMS = ("BTCUSDT", "ETHUSDT", "XRPUSDT", "ADAUSDT", "LINKUSDT", "LTCUSDT")
START = int(datetime(2022, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)


def _script():
    spec = importlib.util.spec_from_file_location("holdout_b2_stage_run", ROOT / "scripts/research/holdout_b2_stage_run.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def env(tmp_path, monkeypatch):
    data = tmp_path / "data"
    db = data / "research" / "holdout_b2" / "bars_4h.db"
    db.parent.mkdir(parents=True)
    with sqlite3.connect(db) as conn:
        conn.execute(ho.BARS_SCHEMA)
        conn.execute("CREATE TABLE files (kind TEXT, symbol TEXT, period TEXT, sha256 TEXT, rows INTEGER)")
        conn.execute("INSERT INTO files VALUES ('um_4h', 'BTCUSDT', '2022-01', 'ab', 186)")
        for k, s in enumerate(SYMS):
            for i in range(6 * 40):
                t = START + i * ho.H4_MS
                buy = 400.0 + 30 * k + 20 * ((i * (k + 1)) % 5)
                conn.execute("INSERT INTO bars_4h VALUES ('um', ?, ?, 1.0, 1000.0, ?)", (s, t, buy))
                conn.execute("INSERT INTO bars_4h VALUES ('spot', ?, ?, ?, 1.0, 0.5)",
                             (s, t, 100.0 + 0.3 * ((i * (k + 2)) % 7) + 0.01 * k * i))
    tracked = tmp_path / "frozen.txt"
    tracked.write_text("frozen\n", encoding="utf-8")
    module = _script()
    lock = tmp_path / "lock.json"
    lock.write_text(json.dumps({"data_fingerprint": module.data_fingerprint(db),
                                "files": {"frozen.txt": hashlib.sha256(b"frozen\n").hexdigest()}}), encoding="utf-8")
    monkeypatch.setattr(module, "ROOT", tmp_path)
    # a registry of its own: the repo registry records the real batch-2 window as used since its run
    (tmp_path / "evidence.md").write_text("x", encoding="utf-8")
    registry = tmp_path / "usage.json"
    registry.write_text(json.dumps({"entries": [
        {"id": "OFLOW", "family": "orderflow", "symbols": "all", "start": "2023-06-01", "end": "2023-08-01",
         "used_by": "test", "evidence_ref": "evidence.md"}]}), encoding="utf-8")
    monkeypatch.setattr(module, "unused_check",
                        lambda symbols, segments: ho.unused_check(symbols, segments=segments, path=registry,
                                                                  root=tmp_path))
    monkeypatch.setattr(module, "SEGMENTS", ((date(2022, 1, 2), date(2022, 2, 5)),))
    monkeypatch.setattr(module, "V2_SYMBOLS", SYMS)
    out = tmp_path / "result.json"
    return module, ["--data-dir", str(data), "--lock", str(lock), "--out", str(out)], out, tracked, db


def test_evaluates_once_and_never_overwrites(env):
    module, argv, out, _, _ = env
    assert module.main(argv) == 0
    first = out.read_bytes()
    unit = json.loads(first)["units"]["HO-TAKER-4H"]
    assert unit["verdict"] in ("ADVANCE", "FAIL", "EVIDENCE MISSING") and unit["n_periods"] == 35 * 6
    assert module.main(argv) == 0 and out.read_bytes() == first


def test_changed_lock_file_or_data_refuses(env):
    module, argv, out, tracked, db = env
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE files SET sha256 = 'cd'")
    assert module.main(argv) == 2 and not out.exists()
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE files SET sha256 = 'ab'")
    tracked.write_text("edited\n", encoding="utf-8")
    assert module.main(argv) == 2 and not out.exists()


def test_used_window_or_thin_data_refuses(env, monkeypatch):
    module, argv, out, _, _ = env
    monkeypatch.setattr(module, "SEGMENTS", ((date(2023, 6, 1), date(2023, 7, 1)),))
    assert module.main(argv) == 2 and not out.exists()
    monkeypatch.setattr(module, "SEGMENTS", ((date(2022, 1, 2), date(2022, 6, 30)),))
    assert module.main(argv) == 2 and not out.exists()
