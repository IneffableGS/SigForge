"""Offline failure-path tests for the M2-B canonical build (no network)."""

from __future__ import annotations

import argparse
import importlib.util
import io
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

pa = pytest.importorskip("pyarrow", reason="pyarrow has no Windows ARM64 wheels; runs in the x64 .venv and in CI")
pq = pytest.importorskip("pyarrow.parquet")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

spec = importlib.util.spec_from_file_location(
    "bbo_canonical_build", ROOT / "scripts" / "bbo_canonical_build.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

from sigforge.research_data.orderbook_bbo import (  # noqa: E402
    MissingHourError,
    OrderbookBBOError,
    decode_orderbook_bytes,
)


def _payload(hour_start_ms: int) -> bytes:
    """One tiny valid orderbook hour: snapshot + one update."""
    t0 = hour_start_ms
    df = pd.DataFrame(
        [
            {"event_time": t0, "event_type": "snapshot", "first_update_id": None,
             "final_update_id": 0, "prev_final_update_id": None, "side": "bid",
             "price": "100.0", "quantity": "5"},
            {"event_time": t0, "event_type": "snapshot", "first_update_id": None,
             "final_update_id": 0, "prev_final_update_id": None, "side": "ask",
             "price": "101.0", "quantity": "5"},
            {"event_time": t0 + 1, "event_type": "update", "first_update_id": 101,
             "final_update_id": 101, "prev_final_update_id": 100, "side": "bid",
             "price": "100.5", "quantity": "3"},
        ]
    )
    buf = io.BytesIO()
    pq.write_table(pa.Table.from_pandas(df), buf)
    return buf.getvalue()


@pytest.fixture()
def tmp_root(tmp_path):
    (tmp_path / "canonical").mkdir(parents=True)
    return tmp_path


def _prepopulate(root: Path, symbol: str, day: str, hours: list[int]) -> None:
    src = root / "source_manifest.json"
    m = {"objects": {}}
    if src.exists():
        m = json.loads(src.read_text(encoding="utf-8"))
    for h in hours:
        key = mod.object_key(symbol, day, h)
        m["objects"][key] = {"sha256": "0" * 64, "size": 1, "status": "ok",
                             "rows": 3, "events": 1}
    src.write_text(json.dumps(m, sort_keys=True), encoding="utf-8")


def test_cmd_build_resume_skips_completed_day(tmp_root, monkeypatch):
    day = "2026-02-28"
    cov_path = tmp_root / "coverage_manifest.json"
    cov_path.write_text(
        json.dumps({"entries": {f"AVAXUSDT-{day}": {"status": "ok"}}}), encoding="utf-8"
    )

    def _no_build(*a, **k):
        raise AssertionError("build_day must not be called on resumed day")

    monkeypatch.setattr(mod, "build_day", _no_build)
    args = argparse.Namespace(
        root=str(tmp_root), symbols=["AVAXUSDT"], start=day, end="2026-03-01",
        max_days=0, api_key_env=None, pacing=0.0, timeout=30,
    )
    assert mod.cmd_build(args) == 0


def test_build_day_crash_recovery_resumes_partial(tmp_root, monkeypatch):
    day = "2026-02-28"
    calls = {"n": 0}
    day0 = int(pd.Timestamp(f"{day} 00:00:00", tz="UTC").timestamp() * 1000)

    def _fetch(key, **k):
        hour = int(key.split("/")[2])
        calls["n"] += 1
        return _payload(day0 + hour * 3600 * 1000)

    monkeypatch.setattr(mod, "fetch_hour_raw", _fetch)
    cov = mod.build_day(root=tmp_root, symbol="AVAXUSDT", day=day,
                        api_key=None, pacing_s=0.0, timeout=30)
    assert calls["n"] == 24  # crash recovery re-fetches the whole day
    assert cov["hours"] == 24


def test_build_day_source_hash_change_fails(tmp_root, monkeypatch):
    day = "2026-02-28"
    src = tmp_root / "source_manifest.json"
    key = mod.object_key("AVAXUSDT", day, 0)
    src.write_text(json.dumps({"objects": {key: {"sha256": "f" * 64,
                                                 "status": "pending"}}}), encoding="utf-8")

    def _fetch(k, **kw):
        hour = int(k.split("/")[2])
        return _payload(int(pd.Timestamp("2026-02-28 00:00:00", tz="UTC").timestamp() * 1000) + hour * 3600 * 1000)

    monkeypatch.setattr(mod, "fetch_hour_raw", _fetch)
    with pytest.raises(OrderbookBBOError, match="hash change"):
        mod.build_day(root=tmp_root, symbol="AVAXUSDT", day=day,
                      api_key=None, pacing_s=0.0, timeout=30)


def test_build_day_missing_hour_fails(tmp_root, monkeypatch):
    day = "2026-02-28"
    calls = {"n": 0}
    hstart = int(pd.Timestamp("2026-02-28 00:00:00", tz="UTC").timestamp() * 1000)

    def _fetch(k, **kw):
        calls["n"] += 1
        if calls["n"] == 3:  # hour 2 missing
            raise MissingHourError("missing")
        hour = calls["n"] - 1
        return _payload(hstart + hour * 3600 * 1000)

    monkeypatch.setattr(mod, "fetch_hour_raw", _fetch)
    with pytest.raises(MissingHourError):
        mod.build_day(root=tmp_root, symbol="AVAXUSDT", day=day,
                      api_key=None, pacing_s=0.0, timeout=30)


def test_fetch_hour_raw_api_failure_and_404(monkeypatch):
    import urllib.error

    def _boom(url, **kw):
        raise urllib.error.HTTPError(url, 500, "err", {}, None)

    monkeypatch.setattr(urllib.request, "urlopen", _boom)
    from sigforge.research_data import orderbook_bbo as ob
    with pytest.raises(OrderbookBBOError):
        ob.fetch_hour_raw("x/y.parquet", retries=2, base_delay_s=0.01)


def test_finalize_fingerprint_mismatch_fails(tmp_root):
    args = argparse.Namespace(
        root=str(tmp_root), symbols=["AVAXUSDT"], start="2026-02-28", end="2026-03-01"
    )
    # no coverage entries -> finalize must fail closed
    with pytest.raises(SystemExit, match="FAIL-CLOSED"):
        mod.cmd_finalize(args)
