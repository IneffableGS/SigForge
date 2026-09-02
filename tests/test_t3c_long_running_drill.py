"""T3-C — accelerated long-running reliability drill (synthetic time/scale).

Proves bounded storage, task liveness / silent-death detection, duplicate
side-effect prevention and lifecycle evidence without real 30-365d waits.
"""

from __future__ import annotations

import asyncio
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.application.task_registry import TaskRegistry
from sigforge.persistence.storage_lifecycle import (
    STORAGE_REGISTRY,
    archive_and_trim,
    storage_snapshot,
    trim_market_cache_expired,
)


def _seed_decision_ledger_days(tmp_path: Path, days: int, rows_per_day: int) -> Path:
    db = tmp_path / "sigforge_decision_ledger.db"
    now = datetime.now(timezone.utc)
    with sqlite3.connect(db) as conn:
        conn.execute(
            "CREATE TABLE decision_ledger (id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " correlation_id TEXT NOT NULL, stage TEXT NOT NULL, ref_id TEXT,"
            " payload TEXT NOT NULL, created_at TEXT NOT NULL, event_id TEXT)"
        )
        for day in range(days):
            ts = (now - timedelta(days=day)).isoformat()
            for i in range(rows_per_day):
                conn.execute(
                    "INSERT INTO decision_ledger (correlation_id, stage, payload, created_at)"
                    " VALUES (?, 'stage', '{}', ?)",
                    (f"d{day}-{i}", ts),
                )
    return db


def test_storage_drill_bounded_live_rows_after_archive(tmp_path: Path) -> None:
    """400 synthetic days -> trim keeps only the 365d retention window live."""
    db = _seed_decision_ledger_days(tmp_path, days=400, rows_per_day=10)
    now = datetime.now(timezone.utc)
    snap_before = {s["name"]: s for s in storage_snapshot(tmp_path)}
    assert snap_before["decision_ledger"]["row_count"] == 4000

    store = next(s for s in STORAGE_REGISTRY if s.name == "decision_ledger")
    res = archive_and_trim(
        store, tmp_path, tmp_path / "archive",
        cutoff=now - timedelta(days=365), now=now,
    )
    assert res["archived"] >= 340  # ~34-35 synthetic days (days 365..399) archived
    with sqlite3.connect(db) as conn:
        remaining = conn.execute("SELECT COUNT(*) FROM decision_ledger").fetchone()[0]
    # live rows = days 0..365 (366 days * 10) - boundary exactness is
    # day-based; assert bounded <= 3660 and > 0.
    assert remaining == 4000 - res["archived"]
    assert 0 < remaining <= 3660
    snap_after = {s["name"]: s for s in storage_snapshot(tmp_path)}
    assert snap_after["decision_ledger"]["row_count"] == remaining


def test_market_cache_drill_removes_expired_at_scale(tmp_path: Path) -> None:
    now = datetime.now(timezone.utc)
    db = tmp_path / "sigforge_market_cache.db"
    with sqlite3.connect(db) as conn:
        conn.execute(
            "CREATE TABLE market_data_cache (cache_key TEXT PRIMARY KEY,"
            " payload TEXT, expires_at REAL)"
        )
        conn.executemany(
            "INSERT INTO market_data_cache (cache_key, payload, expires_at) VALUES (?,?,?)",
            [
                (f"expired-{i}", "x", (now - timedelta(seconds=1)).timestamp())
                for i in range(1000)
            ]
            + [(f"future-{i}", "y", (now + timedelta(hours=1)).timestamp()) for i in range(10)],
        )
    res = trim_market_cache_expired(tmp_path, now=now)
    assert res["deleted_expired"] == 1000
    with sqlite3.connect(db) as conn:
        n = conn.execute("SELECT COUNT(*) FROM market_data_cache").fetchone()[0]
    assert n == 10


def test_task_liveness_and_silent_death_detection() -> None:
    reg = TaskRegistry()
    reg.register("periodic_risk_halting", owner="trading_runtime", cadence_sec=300)

    # Accelerated healthy ticks
    for _ in range(120):  # ~10 hours of 5-min ticks compressed
        reg.tick("periodic_risk_halting")
    # Exceptions observed without killing liveness
    for _ in range(3):
        reg.exception("periodic_risk_halting", RuntimeError("venue timeout"))
    snap = {s["name"]: s for s in reg.snapshot()}["periodic_risk_halting"]
    assert snap["status"] == "running"
    assert snap["exception_count"] == 3
    assert snap["last_tick"] is not None

    # Silent death: normal completion while expected running -> dead
    reg.dead("periodic_risk_halting")
    assert {s["name"]: s for s in reg.snapshot()}["periodic_risk_halting"]["status"] == "dead"


def test_observe_done_callback_detects_normal_exit_as_dead() -> None:
    reg = TaskRegistry()

    async def _run_and_return() -> None:
        reg.register("fake_task", owner="test", cadence_sec=10)
        reg.tick("fake_task")

    async def _main() -> None:
        task = asyncio.create_task(_run_and_return())
        # mirror api lifespan _observe semantics
        def observe(name, t):
            if t.cancelled():
                reg.stop(name)
            elif t.exception() is not None:
                reg.fail(name, t.exception())
            else:
                reg.dead(name)

        task.add_done_callback(lambda t: observe("fake_task", t))
        await task
        await asyncio.sleep(0)

    asyncio.run(_main())
    assert {s["name"]: s for s in reg.snapshot()}["fake_task"]["status"] == "dead"


def test_duplicate_side_effect_prevented_single_flight(tmp_path: Path) -> None:
    from sigforge.contracts.intent import ExitSpec, IntentType, TradeIntent
    from sigforge.layer5_execution.submission.ledger import IntentSubmissionLedger
    from decimal import Decimal
    from datetime import timezone

    ledger = IntentSubmissionLedger(tmp_path / "submission_ledger.db")
    intent = TradeIntent(
        intent_id="dup-1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.5,
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.05")),
        valid_until=datetime.now(timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="drill",
    )
    assert ledger.claim(intent) is True
    assert ledger.claim(intent) is False  # duplicate claim no side effect
