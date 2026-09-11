"""Research-only tests for L1 BBO/trades forward collector."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "scripts/research/microstructure/collector.py"


def _mod():
    spec = importlib.util.spec_from_file_location("micro_collector", MOD)
    m = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    return m


def _bbo() -> dict:
    return {
        "e": "bookTicker",
        "u": 123,
        "s": "BTCUSDT",
        "b": "100.0",
        "B": "1.0",
        "a": "100.1",
        "A": "2.0",
        "T": 1700000000000,
        "E": 1700000000000,
    }


def _trade() -> dict:
    return {
        "e": "trade",
        "t": 55,
        "s": "BTCUSDT",
        "p": "100.05",
        "q": "0.5",
        "T": 1700000000000,
        "m": False,
    }


def test_parse_bbo_valid() -> None:
    m = _mod()
    rec = m.parse_event(_bbo(), local_ms=1)
    assert rec["event_type"] == "bbo"
    assert rec["bid_price"] == 100.0
    assert rec["ask_price"] == 100.1
    assert rec["market"] == "usdt-m-futures"


def test_invalid_bbo_bid_above_ask_rejected() -> None:
    m = _mod()
    msg = _bbo()
    msg["b"] = "100.5"
    assert m.parse_event(msg, local_ms=1) is None


def test_missing_trade_id_rejected() -> None:
    m = _mod()
    msg = _trade()
    del msg["t"]
    assert m.parse_event(msg, local_ms=1) is None


def test_dedupe_same_event_identity(tmp_path) -> None:
    m = _mod()
    store = m.DailyJsonlStore(tmp_path)
    rec = m.parse_event(_bbo(), local_ms=1)
    assert rec is not None
    store.write(rec)
    store.write(rec)
    assert store.duplicate_count == 1


def test_restart_dedupes_from_partition(tmp_path) -> None:
    m = _mod()
    rec = m.parse_event(_bbo(), local_ms=1)
    assert rec is not None
    m.DailyJsonlStore(tmp_path).write(rec)
    store2 = m.DailyJsonlStore(tmp_path)
    store2.write(rec)
    assert store2.duplicate_count == 1
    files = list(tmp_path.rglob("*.jsonl"))
    assert len(files) == 1
    assert len(files[0].read_text(encoding="utf-8").splitlines()) == 1


def test_malformed_json_rejected(tmp_path) -> None:
    m = _mod()
    assert m.parse_event("not json", local_ms=1) is None


def _health_mod():
    spec = importlib.util.spec_from_file_location(
        "micro_health", MOD.parent / "health.py"
    )
    m = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    return m


def test_phase13_stale_collector_is_not_reported_healthy() -> None:
    h = _health_mod()
    health = h.CollectorHealth()
    health.observe_event(now=100.0, exchange_ms=1000)
    snap = health.snapshot(now=130.0, connected=True)
    assert snap["exchange_event_advancing"] is True
    assert snap["stale"] is False
    stale = health.snapshot(now=100.0 + h.STALE_AFTER_SEC + 1, connected=True)
    assert stale["stale"] is True
    assert stale["exchange_event_advancing"] is False
    assert stale["healthy"] is False


def test_stale_becomes_fatal_and_fail_closed() -> None:
    h = _health_mod()
    health = h.CollectorHealth()
    health.observe_event(now=100.0, exchange_ms=1000)
    snap = health.snapshot(now=100.0 + h.FATAL_AFTER_SEC + 1, connected=True)
    assert snap["fatal"] is True
    assert "stale" in snap["fatal_reason"]


def test_writer_stall_detected_when_events_received_not_persisted() -> None:
    h = _health_mod()
    health = h.CollectorHealth()
    health.observe_event(now=100.0, exchange_ms=1000)
    health.observe_writer(now=100.0, received=10, persisted=10)
    health.observe_writer(
        now=100.0 + h.WRITER_STALL_AFTER_SEC + 1, received=50, persisted=10
    )
    snap = health.snapshot(now=100.0 + h.WRITER_STALL_AFTER_SEC + 1, connected=True)
    assert snap["fatal"] is True
    assert "writer" in snap["fatal_reason"]


def test_heartbeat_written_without_new_events(tmp_path, monkeypatch) -> None:
    import asyncio

    m = _mod()
    payload = json.dumps(_bbo())

    class _FakeWS:
        def __init__(self) -> None:
            self.calls = 0

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def recv(self):
            self.calls += 1
            if self.calls == 1:
                return payload
            raise asyncio.TimeoutError()

    monkeypatch.setattr(m.websockets, "connect", lambda *a, **k: _FakeWS())
    hb = tmp_path / "heartbeat.json"
    stats = asyncio.run(
        m.run_collector(seconds=1, output_root=tmp_path / "raw", heartbeat_path=hb)
    )
    assert stats["persisted"] == 1
    data = json.loads(hb.read_text(encoding="utf-8"))
    assert "websocket_connected" in data
    assert "exchange_event_advancing" in data
    assert "healthy" in data


def _supervisor_mod():
    spec = importlib.util.spec_from_file_location(
        "micro_supervisor", MOD.parent / "supervisor.py"
    )
    m = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    return m


def test_supervisor_window_is_72h() -> None:
    from datetime import datetime, timezone

    s = _supervisor_mod()
    start = datetime(2026, 9, 11, tzinfo=timezone.utc)
    assert s.window_end(start) == datetime(2026, 9, 14, tzinfo=timezone.utc)


def test_supervisor_marks_stale_child_unhealthy() -> None:
    from datetime import datetime, timedelta, timezone

    s = _supervisor_mod()
    now = datetime(2026, 9, 11, 12, 0, tzinfo=timezone.utc)
    stale = {
        "websocket_connected": True,
        "exchange_event_advancing": False,
        "fatal": False,
        "last_heartbeat_time": (now - timedelta(seconds=300)).isoformat(),
    }
    ok, reason = s.evaluate_child(stale, now=now)
    assert ok is False
    assert "stale" in reason or "advancing" in reason


def test_supervisor_allows_startup_warmup_grace() -> None:
    from datetime import datetime, timedelta, timezone

    s = _supervisor_mod()
    now = datetime(2026, 9, 11, 12, 0, tzinfo=timezone.utc)
    warm = {
        "websocket_connected": True,
        "exchange_event_advancing": False,
        "fatal": False,
        "last_heartbeat_time": now.isoformat(),
    }
    ok, reason = s.evaluate_child(
        warm, now=now, grace_until=now + timedelta(seconds=120)
    )
    assert ok is True
    assert "warming" in reason
