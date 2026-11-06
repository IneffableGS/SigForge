"""Point-in-time Hyperliquid wallet positioning (HG-BORROW-1025 item 3). Data only.

Hyperliquid positions are public. Two cohorts are selected from the public
leaderboard *as it stands at selection time* and stored with that timestamp,
so a later study can only use membership that was knowable then (no
look-ahead, no survivorship by today's ranking):

* ``whale``: the ``COHORT_SIZE`` largest accounts by leaderboard account value;
* ``smart``: the ``COHORT_SIZE`` best 30-day PnL among accounts with at least
  ``SMART_MIN_ACCOUNT_USD``.

Cohorts are re-selected once a day. Each snapshot reads every member's
``clearinghouseState`` (account value from the clearinghouse, not the
leaderboard, which can lag) and stores the raw positions plus per-cohort,
per-coin aggregates: long / short notional, net notional, holder counts and
notional-weighted leverage. Nothing here feeds a decision; a hypothesis must
be pre-registered and measured first.
"""
from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

LEADERBOARD_URL = "https://stats-data.hyperliquid.xyz/Mainnet/leaderboard"
INFO_URL = "https://api.hyperliquid.xyz/info"
COHORT_SIZE = 100
SMART_MIN_ACCOUNT_USD = 100_000.0
COHORT_MAX_AGE = timedelta(hours=24)
PAUSE_S = 0.1  # clearinghouseState weight 2 against 1200/min
DB_PATH = Path("hyperliquid") / "positioning.db"

FetchLeaderboard = Callable[[], Awaitable[list[dict]]]
FetchState = Callable[[str], Awaitable[dict]]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS cohort_members (
    selected_at TEXT NOT NULL, cohort TEXT NOT NULL, rank INTEGER NOT NULL, address TEXT NOT NULL,
    leaderboard_account_value REAL, month_pnl REAL, alltime_pnl REAL,
    PRIMARY KEY (selected_at, cohort, address)
);
CREATE TABLE IF NOT EXISTS positions (
    snapshot_at TEXT NOT NULL, address TEXT NOT NULL, coin TEXT NOT NULL,
    size REAL NOT NULL, entry_px REAL, position_value REAL, leverage REAL,
    unrealized_pnl REAL, account_value REAL,
    PRIMARY KEY (snapshot_at, address, coin)
);
CREATE TABLE IF NOT EXISTS cohort_positioning (
    snapshot_at TEXT NOT NULL, cohort TEXT NOT NULL, cohort_selected_at TEXT NOT NULL, coin TEXT NOT NULL,
    long_notional REAL NOT NULL, short_notional REAL NOT NULL, net_notional REAL NOT NULL,
    n_long INTEGER NOT NULL, n_short INTEGER NOT NULL, weighted_leverage REAL,
    members INTEGER NOT NULL, members_read INTEGER NOT NULL,
    PRIMARY KEY (snapshot_at, cohort, coin)
);
CREATE TABLE IF NOT EXISTS snapshots (
    snapshot_at TEXT PRIMARY KEY, members INTEGER NOT NULL, read_ok INTEGER NOT NULL, read_failed INTEGER NOT NULL
);
"""


DECISION_WINDOW_HOURS = 3  # = layer7_evolution.research.amended_units.HLPOS_DECISION_WINDOW_HOURS


def decision_backup_needed(db_path: str | Path, now: datetime) -> bool:
    """True when ``now`` is inside the H-HLPOS decision window and it has no snapshot yet.

    H-HLPOS-24H decides on the first snapshot in [00:00, 03:00) UTC (UNIT-AMENDMENT-2026-11-04 widened it
    from [00:00, 01:00) because the host sleeps through the early morning). A backup run late in the window
    takes a snapshot only then, so the normal :39 snapshot stays the first one whenever it exists, and a
    late start outside the window does nothing.
    """
    now = now.astimezone(timezone.utc)
    if now.hour >= DECISION_WINDOW_HOURS:
        return False
    if not Path(db_path).is_file():
        return True
    day = now.date().isoformat()
    with sqlite3.connect(f"file:{Path(db_path).as_posix()}?mode=ro", uri=True) as conn:
        row = conn.execute("SELECT 1 FROM snapshots WHERE snapshot_at >= ? AND snapshot_at < ? LIMIT 1",
                           (f"{day}T00:00", f"{day}T{DECISION_WINDOW_HOURS:02d}:00")).fetchone()
    return row is None


def _window(row: dict, name: str) -> dict:
    for key, value in row.get("windowPerformances") or []:
        if key == name:
            return value or {}
    return {}


def _f(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def select_cohorts(rows: list[dict], *, size: int = COHORT_SIZE,
                   smart_min_account: float = SMART_MIN_ACCOUNT_USD) -> dict[str, list[dict]]:
    """Cohorts from one leaderboard snapshot (pure)."""
    parsed = []
    for row in rows:
        address = str(row.get("ethAddress") or "").lower()
        account = _f(row.get("accountValue"))
        if not address or account is None:
            continue
        parsed.append({"address": address, "account_value": account,
                       "month_pnl": _f(_window(row, "month").get("pnl")),
                       "alltime_pnl": _f(_window(row, "allTime").get("pnl"))})
    whales = sorted(parsed, key=lambda r: r["account_value"], reverse=True)[:size]
    smart = sorted((r for r in parsed if r["account_value"] >= smart_min_account and r["month_pnl"] is not None),
                   key=lambda r: r["month_pnl"], reverse=True)[:size]
    return {"whale": whales, "smart": smart}


def parse_positions(state: dict) -> tuple[float | None, list[dict]]:
    """(account value, positions) from a clearinghouseState response."""
    account = _f((state.get("marginSummary") or {}).get("accountValue"))
    out = []
    for item in state.get("assetPositions") or []:
        pos = item.get("position") or {}
        size = _f(pos.get("szi"))
        if not size:
            continue
        lev = pos.get("leverage") or {}
        out.append({"coin": str(pos.get("coin")), "size": size, "entry_px": _f(pos.get("entryPx")),
                    "position_value": abs(_f(pos.get("positionValue")) or 0.0),
                    "leverage": _f(lev.get("value")) if isinstance(lev, dict) else _f(lev),
                    "unrealized_pnl": _f(pos.get("unrealizedPnl"))})
    return account, out


def aggregate(positions_by_address: dict[str, list[dict]]) -> dict[str, dict[str, Any]]:
    """Per-coin long / short notional, counts and notional-weighted leverage."""
    coins: dict[str, dict[str, Any]] = {}
    for positions in positions_by_address.values():
        for p in positions:
            c = coins.setdefault(p["coin"], {"long_notional": 0.0, "short_notional": 0.0, "n_long": 0,
                                             "n_short": 0, "_lev_w": 0.0, "_lev_n": 0.0})
            value = p["position_value"]
            if p["size"] > 0:
                c["long_notional"] += value
                c["n_long"] += 1
            else:
                c["short_notional"] += value
                c["n_short"] += 1
            if p.get("leverage") is not None and value:
                c["_lev_w"] += p["leverage"] * value
                c["_lev_n"] += value
    for c in coins.values():
        c["net_notional"] = c["long_notional"] - c["short_notional"]
        c["weighted_leverage"] = c["_lev_w"] / c["_lev_n"] if c["_lev_n"] else None
        del c["_lev_w"], c["_lev_n"]
    return coins


class PositioningStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.path))

    def latest_cohorts(self) -> tuple[str | None, dict[str, list[str]]]:
        with self._connect() as conn:
            row = conn.execute("SELECT MAX(selected_at) FROM cohort_members").fetchone()
            if not row or row[0] is None:
                return None, {}
            selected_at = row[0]
            cohorts: dict[str, list[str]] = {}
            for cohort, address in conn.execute(
                    "SELECT cohort, address FROM cohort_members WHERE selected_at = ? ORDER BY cohort, rank",
                    (selected_at,)):
                cohorts.setdefault(cohort, []).append(address)
        return selected_at, cohorts

    def save_cohorts(self, selected_at: str, cohorts: dict[str, list[dict]]) -> None:
        with self._connect() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO cohort_members VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(selected_at, name, rank, m["address"], m["account_value"], m["month_pnl"], m["alltime_pnl"])
                 for name, members in cohorts.items() for rank, m in enumerate(members, 1)],
            )

    def save_snapshot(self, snapshot_at: str, cohort_selected_at: str, cohorts: dict[str, list[str]],
                      states: dict[str, tuple[float | None, list[dict]]], failed: int) -> None:
        with self._connect() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO positions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(snapshot_at, address, p["coin"], p["size"], p["entry_px"], p["position_value"], p["leverage"],
                  p["unrealized_pnl"], account) for address, (account, positions) in states.items()
                 for p in positions],
            )
            for name, members in cohorts.items():
                read = {a: states[a][1] for a in members if a in states}
                for coin, agg in aggregate(read).items():
                    conn.execute(
                        "INSERT OR REPLACE INTO cohort_positioning VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (snapshot_at, name, cohort_selected_at, coin, agg["long_notional"], agg["short_notional"],
                         agg["net_notional"], agg["n_long"], agg["n_short"], agg["weighted_leverage"],
                         len(members), len(read)),
                    )
            members_all = {a for m in cohorts.values() for a in m}
            conn.execute("INSERT OR REPLACE INTO snapshots VALUES (?, ?, ?, ?)",
                         (snapshot_at, len(members_all), len(states), failed))

    def positioning(self, coin: str, cohort: str, *, limit: int = 200) -> list[dict]:
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            return [dict(r) for r in conn.execute(
                "SELECT * FROM cohort_positioning WHERE coin = ? AND cohort = ? ORDER BY snapshot_at DESC LIMIT ?",
                (coin, cohort, limit))]


async def run_snapshot(
    store: PositioningStore,
    *,
    fetch_leaderboard: FetchLeaderboard,
    fetch_state: FetchState,
    now: datetime | None = None,
    pause_s: float = 0.0,
) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    selected_at, cohorts = store.latest_cohorts()
    reselected = False
    if selected_at is None or now - datetime.fromisoformat(selected_at) >= COHORT_MAX_AGE:
        chosen = select_cohorts(await fetch_leaderboard())
        selected_at = now.isoformat()
        store.save_cohorts(selected_at, chosen)
        cohorts = {name: [m["address"] for m in members] for name, members in chosen.items()}
        reselected = True
    states: dict[str, tuple[float | None, list[dict]]] = {}
    failed = 0
    for address in sorted({a for m in cohorts.values() for a in m}):
        try:
            states[address] = parse_positions(await fetch_state(address))
        except Exception:  # noqa: BLE001 - one unreadable account must not stop the snapshot
            failed += 1
        if pause_s:
            await asyncio.sleep(pause_s)
    snapshot_at = now.isoformat()
    store.save_snapshot(snapshot_at, selected_at, cohorts, states, failed)
    return {"snapshot_at": snapshot_at, "cohort_selected_at": selected_at, "cohort_reselected": reselected,
            "members": len({a for m in cohorts.values() for a in m}), "read_ok": len(states),
            "read_failed": failed}


async def run_live_snapshot(data_dir: str | Path) -> dict[str, Any]:
    from sigforge.layer1_data.http_client import market_data_http_client

    store = PositioningStore(Path(data_dir) / DB_PATH)
    async with market_data_http_client(timeout=60.0) as client:
        async def fetch_leaderboard() -> list[dict]:
            resp = await client.get(LEADERBOARD_URL)
            resp.raise_for_status()
            data = resp.json()
            return data.get("leaderboardRows", []) if isinstance(data, dict) else data

        async def fetch_state(address: str) -> dict:
            resp = await client.post(INFO_URL, json={"type": "clearinghouseState", "user": address})
            resp.raise_for_status()
            return resp.json()

        return await run_snapshot(store, fetch_leaderboard=fetch_leaderboard, fetch_state=fetch_state,
                                  pause_s=PAUSE_S)
