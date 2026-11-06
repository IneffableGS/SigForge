"""Hyperliquid positioning: point-in-time cohorts, position parsing, aggregation, snapshots."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.layer1_data.hyperliquid_positioning import (
    PositioningStore,
    aggregate,
    parse_positions,
    run_snapshot,
    select_cohorts,
)

NOW = datetime(2026, 10, 25, 16, 0, tzinfo=timezone.utc)


def _row(addr: str, account: float, month: float) -> dict:
    return {"ethAddress": addr, "accountValue": str(account),
            "windowPerformances": [["day", {"pnl": "0"}], ["month", {"pnl": str(month)}],
                                   ["allTime", {"pnl": str(month * 3)}]]}


def _state(account: float, *positions: tuple[str, float, float, float]) -> dict:
    return {"marginSummary": {"accountValue": str(account)},
            "assetPositions": [{"position": {"coin": c, "szi": str(s), "positionValue": str(v), "entryPx": "1",
                                             "leverage": {"type": "cross", "value": lev}, "unrealizedPnl": "0"}}
                               for c, s, v, lev in positions]}


def test_cohorts_are_selected_from_the_snapshot() -> None:
    rows = [_row("0xA", 5e6, -10), _row("0xB", 2e6, 900), _row("0xC", 50_000, 99_999), _row("0xD", 3e5, 500),
            {"ethAddress": "", "accountValue": "1"}]
    cohorts = select_cohorts(rows, size=2)
    assert [m["address"] for m in cohorts["whale"]] == ["0xa", "0xb"]
    # 0xC has the best PnL but is below the account floor
    assert [m["address"] for m in cohorts["smart"]] == ["0xb", "0xd"]


def test_parse_and_aggregate_positions() -> None:
    account, pos = parse_positions(_state(1000, ("BTC", 0.5, 30_000, 5), ("ETH", -2.0, 6_000, 10), ("SOL", 0, 0, 1)))
    assert account == 1000 and [p["coin"] for p in pos] == ["BTC", "ETH"]
    agg = aggregate({"a": pos, "b": parse_positions(_state(1, ("BTC", -1.0, 10_000, 20)))[1]})
    assert agg["BTC"]["long_notional"] == 30_000 and agg["BTC"]["short_notional"] == 10_000
    assert agg["BTC"]["net_notional"] == 20_000 and (agg["BTC"]["n_long"], agg["BTC"]["n_short"]) == (1, 1)
    assert agg["BTC"]["weighted_leverage"] == (5 * 30_000 + 20 * 10_000) / 40_000


def test_snapshot_keeps_cohorts_for_a_day_and_survives_bad_accounts(tmp_path: Path) -> None:
    store = PositioningStore(tmp_path / "p.db")
    boards: list[int] = []

    async def leaderboard() -> list[dict]:
        boards.append(1)
        return [_row("0xA", 5e6, 10), _row("0xB", 2e6, 900)]

    async def state(address: str) -> dict:
        if address == "0xb":
            raise RuntimeError("timeout")
        return _state(5e6, ("BTC", 1.0, 70_000, 3))

    first = asyncio.run(run_snapshot(store, fetch_leaderboard=leaderboard, fetch_state=state, now=NOW))
    assert first["cohort_reselected"] and first["read_ok"] == 1 and first["read_failed"] == 1
    later = asyncio.run(run_snapshot(store, fetch_leaderboard=leaderboard, fetch_state=state,
                                     now=NOW + timedelta(hours=1)))
    assert not later["cohort_reselected"] and len(boards) == 1
    asyncio.run(run_snapshot(store, fetch_leaderboard=leaderboard, fetch_state=state, now=NOW + timedelta(hours=25)))
    assert len(boards) == 2

    rows = store.positioning("BTC", "whale")
    assert len(rows) == 3 and rows[-1]["cohort_selected_at"] == NOW.isoformat()
    assert rows[-1]["members"] == 2 and rows[-1]["members_read"] == 1 and rows[-1]["long_notional"] == 70_000


def test_decision_backup_only_inside_the_window_and_only_when_missing(tmp_path):
    import sqlite3
    from datetime import datetime, timezone

    from sigforge.layer1_data.hyperliquid_positioning import decision_backup_needed

    db = tmp_path / "positioning.db"
    in_window = datetime(2026, 10, 27, 0, 50, tzinfo=timezone.utc)
    assert decision_backup_needed(db, in_window)  # no database yet
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE snapshots (snapshot_at TEXT PRIMARY KEY, members INTEGER, read_ok INTEGER, read_failed INTEGER)")
        conn.execute("INSERT INTO snapshots VALUES ('2026-10-26T23:39:00+00:00', 1, 1, 0)")
    assert decision_backup_needed(db, in_window)  # yesterday's snapshot does not count
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO snapshots VALUES ('2026-10-27T00:39:12.5+00:00', 1, 1, 0)")
    assert not decision_backup_needed(db, in_window)  # the hourly run already covered it
    late = datetime(2026, 10, 28, 3, 7, tzinfo=timezone.utc)  # woke after the window
    assert not decision_backup_needed(db, late)


def test_decision_backup_follows_the_amended_window(tmp_path):
    """UNIT-AMENDMENT-2026-11-04 widened the H-HLPOS decision window to [00:00, 03:00) UTC."""
    import sqlite3
    from datetime import datetime, timezone

    from sigforge.layer1_data.hyperliquid_positioning import DECISION_WINDOW_HOURS, decision_backup_needed
    from sigforge.layer7_evolution.research.amended_units import HLPOS_DECISION_WINDOW_HOURS

    assert DECISION_WINDOW_HOURS == HLPOS_DECISION_WINDOW_HOURS
    db = tmp_path / "positioning.db"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE snapshots (snapshot_at TEXT PRIMARY KEY, members INTEGER, read_ok INTEGER, read_failed INTEGER)")
    at = datetime(2026, 11, 6, 2, 20, tzinfo=timezone.utc)  # host woke at 10:05 local
    assert decision_backup_needed(db, at)
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO snapshots VALUES ('2026-11-06T01:39:00+00:00', 1, 1, 0)")
    assert not decision_backup_needed(db, at)  # the 01:39 hourly snapshot is the decision
