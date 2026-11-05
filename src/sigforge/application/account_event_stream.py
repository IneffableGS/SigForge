"""Account event stream (成交事件流; HG-EXEC-INFRA-1105 step 1a): read-only.

The Binance USDⓈ-M user data stream, kept as an append-only journal of every raw event plus one row
per fill, with REST backfill of whatever the stream missed and a reconciliation against REST.

READ-ONLY (HG-EXEC-INFRA-1105 decisions 1 and 5)
------------------------------------------------
- Signed requests go through ``BinanceReadOnlyIncomeClient``'s allowlist, extended here with two reads
  only: ``/fapi/v1/userTrades`` (fills) and ``/fapi/v1/commissionRate`` (the account's fee rates).
- The only non-GET calls are the listen-key session calls on ``/fapi/v1/listenKey`` (POST start, PUT
  keepalive, DELETE close). They carry the API key header only, no signature, and change no order,
  position or balance. Any other method or path is refused before a socket is opened.
- Credentials come from the existing ``BinanceCredentialProvider`` (the caller resolves them); the
  key and secret are never logged or written.

VENUE FACTS (Binance derivatives docs, read 2026-11-05)
-------------------------------------------------------
- User data is on the private route: ``wss://fstream.binance.com/private/ws/<listenKey>``; the legacy
  routes were decommissioned after 2026-04-23. The demo (Demo Trading) base is
  ``wss://demo-fstream.binance.com`` with the same routes (the private path on demo is inferred from
  the route rule and verified live before use).
- A listen key is valid for 60 minutes; PUT extends it by 60 minutes. A connection lives at most 24 h.
  Events of one type are strictly ordered on one connection.
- ``/fapi/v1/userTrades`` needs a symbol and a window of at most 7 days.

TRUTH
-----
Journal rows are execution evidence for diagnostics and reconciliation. They do not replace the
execution-truth path of the execution layer (``layer5_execution``), which is step 2 and needs its own
authorization. A trade event without its fee or ids is kept as a raw event with a parse error and is
never turned into a fill; a fee is never defaulted.
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.application.binance_funding_income import (
    ERROR_AUTH,
    ERROR_FORBIDDEN_ENDPOINT,
    ERROR_MALFORMED,
    BinanceIncomeError,
    BinanceReadOnlyIncomeClient,
    _classify_http,
)

LISTEN_KEY_PATH = "/fapi/v1/listenKey"
USER_TRADES_PATH = "/fapi/v1/userTrades"
COMMISSION_RATE_PATH = "/fapi/v1/commissionRate"
USER_STREAM_BASES = {
    "mainnet": "wss://fstream.binance.com/private/ws/",
    "demo": "wss://demo-fstream.binance.com/private/ws/",
}
MAX_WINDOW_MS = 7 * 24 * 3600 * 1000
MAX_USER_TRADES_LIMIT = 1000
KEEPALIVE_S = 30 * 60
BACKFILL_OVERLAP_MS = 60_000
SOURCE_STREAM = "stream"
SOURCE_REST = "rest_backfill"

StreamTransport = Callable[[str, str, Mapping[str, str], float], tuple[int, str]]


def user_stream_url(environment: str, listen_key: str) -> str:
    if environment not in USER_STREAM_BASES:
        raise ValueError(f"no user data stream for environment {environment!r}")
    return USER_STREAM_BASES[environment] + listen_key


def _default_stream_transport(method: str, url: str, headers: Mapping[str, str], timeout_s: float) -> tuple[int, str]:
    request = urllib.request.Request(url, data=b"", headers=dict(headers), method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            return int(response.status), response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:  # pragma: no cover - exercised live
        return int(exc.code), exc.read().decode("utf-8", "replace")


class AccountEventClient(BinanceReadOnlyIncomeClient):
    """Read-only USDⓈ-M client: fills, fee rates and the user-stream session (no order path)."""

    _read_only_endpoints = BinanceReadOnlyIncomeClient._read_only_endpoints + (USER_TRADES_PATH,
                                                                               COMMISSION_RATE_PATH)
    _user_stream_methods = ("POST", "PUT", "DELETE")

    def __init__(self, *, stream_transport: StreamTransport | None = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._stream_transport = stream_transport or _default_stream_transport

    def _user_stream_request(self, method: str, path: str = LISTEN_KEY_PATH) -> dict[str, Any]:
        if path != LISTEN_KEY_PATH or method not in self._user_stream_methods:
            raise BinanceIncomeError(ERROR_FORBIDDEN_ENDPOINT, f"{method} {path} is not a user-stream session call")
        if self._credentials is None:
            raise BinanceIncomeError(ERROR_AUTH, "credentials not configured")
        status, body = self._stream_transport(method, f"{self._base_url}{path}",
                                              {"X-MBX-APIKEY": self._credentials.api_key}, self._timeout_s)
        if status != 200:
            kind, retryable = _classify_http(status, body)
            raise BinanceIncomeError(kind, f"http {status}", http_status=status, retryable=retryable)
        try:
            payload = json.loads(body or "{}")
        except json.JSONDecodeError as exc:
            raise BinanceIncomeError(ERROR_MALFORMED, "non-json body") from exc
        if not isinstance(payload, dict):
            raise BinanceIncomeError(ERROR_MALFORMED, "listenKey payload is not an object")
        return payload

    def start_user_stream(self) -> str:
        key = self._user_stream_request("POST").get("listenKey")
        if not isinstance(key, str) or not key:
            raise BinanceIncomeError(ERROR_MALFORMED, "listenKey missing")
        return key

    def keepalive_user_stream(self) -> None:
        self._user_stream_request("PUT")

    def close_user_stream(self) -> None:
        self._user_stream_request("DELETE")

    def fetch_user_trades(self, symbol: str, *, start_ms: int, end_ms: int,
                          limit: int = MAX_USER_TRADES_LIMIT) -> list[dict[str, Any]]:
        payload = self._signed_get(USER_TRADES_PATH, {"symbol": symbol, "startTime": int(start_ms),
                                                      "endTime": int(end_ms), "limit": int(limit)})
        if not isinstance(payload, list) or any(not isinstance(row, dict) for row in payload):
            raise BinanceIncomeError(ERROR_MALFORMED, "userTrades payload invalid")
        return payload

    def fetch_commission_rate(self, symbol: str) -> dict[str, Any]:
        payload = self._signed_get(COMMISSION_RATE_PATH, {"symbol": symbol})
        if not isinstance(payload, dict) or "makerCommissionRate" not in payload or \
                "takerCommissionRate" not in payload:
            raise BinanceIncomeError(ERROR_MALFORMED, "commissionRate payload invalid")
        return payload


# ---------------------------------------------------------------- fills


class AccountEventParseError(ValueError):
    pass


@dataclass(frozen=True)
class AccountFill:
    """One venue fill; decimals stay the venue's strings (never re-rounded)."""

    symbol: str
    trade_id: str
    order_id: str
    client_order_id: str
    side: str
    position_side: str
    qty: str
    price: str
    commission: str
    commission_asset: str
    maker: bool
    realized_pnl: str
    trade_ms: int
    source: str


def _require(row: Mapping[str, Any], keys: Iterable[str], what: str) -> None:
    missing = [k for k in keys if row.get(k) in (None, "")]
    if missing:
        raise AccountEventParseError(f"{what} missing {','.join(missing)}")


def fill_from_order_update(event: Mapping[str, Any]) -> AccountFill | None:
    """The fill of an ``ORDER_TRADE_UPDATE`` with execution type TRADE; ``None`` for other events."""
    if event.get("e") != "ORDER_TRADE_UPDATE":
        return None
    order = event.get("o")
    if not isinstance(order, Mapping):
        raise AccountEventParseError("ORDER_TRADE_UPDATE without order object")
    if order.get("x") != "TRADE":
        return None
    _require(order, ("s", "i", "t", "S", "l", "L", "N", "n", "m", "T"), "TRADE update")
    return AccountFill(symbol=str(order["s"]), trade_id=str(order["t"]), order_id=str(order["i"]),
                       client_order_id=str(order.get("c") or ""), side=str(order["S"]),
                       position_side=str(order.get("ps") or ""), qty=str(order["l"]), price=str(order["L"]),
                       commission=str(order["n"]), commission_asset=str(order["N"]), maker=bool(order["m"]),
                       realized_pnl=str(order.get("rp") or ""), trade_ms=int(order["T"]), source=SOURCE_STREAM)


def fill_from_user_trade(row: Mapping[str, Any]) -> AccountFill:
    """One ``/fapi/v1/userTrades`` row (the REST view of the same fill)."""
    _require(row, ("symbol", "id", "orderId", "side", "qty", "price", "commission", "commissionAsset", "time",
                   "maker"), "userTrades row")
    return AccountFill(symbol=str(row["symbol"]), trade_id=str(row["id"]), order_id=str(row["orderId"]),
                       client_order_id="", side=str(row["side"]), position_side=str(row.get("positionSide") or ""),
                       qty=str(row["qty"]), price=str(row["price"]), commission=str(row["commission"]),
                       commission_asset=str(row["commissionAsset"]), maker=bool(row["maker"]),
                       realized_pnl=str(row.get("realizedPnl") or ""), trade_ms=int(row["time"]), source=SOURCE_REST)


# ---------------------------------------------------------------- journal

_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    received_at TEXT NOT NULL,
    event_type TEXT,
    event_ms INTEGER,
    raw TEXT NOT NULL,
    parse_error TEXT
);
CREATE TABLE IF NOT EXISTS fills (
    symbol TEXT NOT NULL,
    trade_id TEXT NOT NULL,
    order_id TEXT NOT NULL,
    client_order_id TEXT NOT NULL,
    side TEXT NOT NULL,
    position_side TEXT NOT NULL,
    qty TEXT NOT NULL,
    price TEXT NOT NULL,
    commission TEXT NOT NULL,
    commission_asset TEXT NOT NULL,
    maker INTEGER NOT NULL,
    realized_pnl TEXT NOT NULL,
    trade_ms INTEGER NOT NULL,
    source TEXT NOT NULL,
    received_at TEXT NOT NULL,
    PRIMARY KEY (symbol, trade_id)
);
"""
_FILL_COLUMNS = ("symbol", "trade_id", "order_id", "client_order_id", "side", "position_side", "qty", "price",
                 "commission", "commission_asset", "maker", "realized_pnl", "trade_ms", "source")


class AccountEventJournal:
    """Append-only raw events + one row per (symbol, trade id); the first source to record a fill wins."""

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self._path)) as conn, conn:
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path)

    @staticmethod
    def _insert_fill(conn: sqlite3.Connection, fill: AccountFill, received_at: str) -> bool:
        values = [getattr(fill, c) for c in _FILL_COLUMNS]
        values[_FILL_COLUMNS.index("maker")] = int(fill.maker)
        cur = conn.execute(f"INSERT OR IGNORE INTO fills ({', '.join(_FILL_COLUMNS)}, received_at) "
                           f"VALUES ({', '.join('?' * len(_FILL_COLUMNS))}, ?)", (*values, received_at))
        return cur.rowcount == 1

    def record_message(self, raw: str, *, received_at: str) -> AccountFill | None:
        fill: AccountFill | None = None
        event_type, event_ms, error = None, None, None
        try:
            event = json.loads(raw)
            if not isinstance(event, dict):
                raise AccountEventParseError("event is not an object")
            event_type, event_ms = event.get("e"), event.get("E")
            fill = fill_from_order_update(event)
        except (ValueError, TypeError) as exc:  # JSONDecodeError and AccountEventParseError are ValueErrors
            error = f"{type(exc).__name__}: {exc}"
        with closing(self._connect()) as conn, conn:
            conn.execute("INSERT INTO events (received_at, event_type, event_ms, raw, parse_error) "
                         "VALUES (?, ?, ?, ?, ?)", (received_at, event_type, event_ms, raw, error))
            if fill is not None:
                self._insert_fill(conn, fill, received_at)
        return fill

    def add_fills(self, fills: Iterable[AccountFill], *, received_at: str) -> int:
        with closing(self._connect()) as conn, conn:
            return sum(self._insert_fill(conn, f, received_at) for f in fills)

    def fills(self) -> list[AccountFill]:
        with closing(self._connect()) as conn:
            rows = conn.execute(f"SELECT {', '.join(_FILL_COLUMNS)} FROM fills ORDER BY trade_ms, symbol, trade_id")
            return [AccountFill(**{**dict(zip(_FILL_COLUMNS, r)), "maker": bool(r[10])}) for r in rows]

    def fill_keys(self, *, start_ms: int, end_ms: int) -> set[tuple[str, str]]:
        with closing(self._connect()) as conn:
            return set(conn.execute("SELECT symbol, trade_id FROM fills WHERE trade_ms BETWEEN ? AND ?",
                                    (start_ms, end_ms)).fetchall())

    def latest_trade_ms(self) -> int | None:
        with closing(self._connect()) as conn:
            return conn.execute("SELECT MAX(trade_ms) FROM fills").fetchone()[0]

    def symbols(self) -> set[str]:
        with closing(self._connect()) as conn:
            return {r[0] for r in conn.execute("SELECT DISTINCT symbol FROM fills")}

    def event_count(self) -> int:
        with closing(self._connect()) as conn:
            return conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]

    def parse_errors(self) -> int:
        with closing(self._connect()) as conn:
            return conn.execute("SELECT COUNT(*) FROM events WHERE parse_error IS NOT NULL").fetchone()[0]

    def fill_counts_by_source(self) -> dict[str, int]:
        with closing(self._connect()) as conn:
            return dict(conn.execute("SELECT source, COUNT(*) FROM fills GROUP BY source ORDER BY source"))


def reconcile(journal: AccountEventJournal, venue_fills: Iterable[AccountFill], *, start_ms: int,
              end_ms: int) -> dict[str, Any]:
    """Venue fills in the window that the journal lacks, and journal fills the venue does not report."""
    venue = {(f.symbol, f.trade_id) for f in venue_fills if start_ms <= f.trade_ms <= end_ms}
    mine = journal.fill_keys(start_ms=start_ms, end_ms=end_ms)
    return {"missing": sorted(venue - mine), "unexpected": sorted(mine - venue), "matched": len(venue & mine)}


def venue_fills(client: AccountEventClient, symbols: Iterable[str], *, start_ms: int, end_ms: int,
                limit: int = MAX_USER_TRADES_LIMIT) -> tuple[list[AccountFill], int]:
    """REST fills of ``symbols`` in [start, end], in windows of at most 7 days, paged; (fills, windows)."""
    out: list[AccountFill] = []
    windows = 0
    for symbol in sorted(set(symbols)):
        a = int(start_ms)
        while a <= end_ms:
            b = min(a + MAX_WINDOW_MS, int(end_ms))
            windows += 1
            s = a
            while True:
                rows = client.fetch_user_trades(symbol, start_ms=s, end_ms=b, limit=limit)
                out.extend(fill_from_user_trade(r) for r in rows)
                if len(rows) < limit:
                    break
                newest = max(int(r["time"]) for r in rows)
                s = newest if newest > s else s + 1  # same-ms rows repeat and are deduplicated by the journal
            a = b + 1
    return out, windows


def backfill(client: AccountEventClient, journal: AccountEventJournal, symbols: Iterable[str], *, start_ms: int,
             end_ms: int, received_at: str, limit: int = MAX_USER_TRADES_LIMIT) -> dict[str, Any]:
    fills, windows = venue_fills(client, symbols, start_ms=start_ms, end_ms=end_ms, limit=limit)
    inserted = journal.add_fills(fills, received_at=received_at)
    return {"start_ms": int(start_ms), "end_ms": int(end_ms), "windows": windows, "fetched": len(fills),
            "inserted": inserted}


# ---------------------------------------------------------------- stream


def _iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc).isoformat()


async def _websocket_connect(url: str):
    import websockets

    # The user stream can be silent for hours, so liveness is the client ping, not message traffic.
    return websockets.connect(url, ping_interval=60, ping_timeout=60, open_timeout=30)


class AccountEventStream:
    """Sessions of: listen key -> REST backfill since the last fill -> connect -> journal every message.

    A dropped or 24-hour-old connection, an expired listen key or any error ends the session; the next
    session backfills the gap from REST before it reconnects, so a fill is never lost, only late.
    """

    def __init__(self, *, client: AccountEventClient, journal: AccountEventJournal, environment: str,
                 symbols: Callable[[], Iterable[str]], state_dir: Path | str, start_ms: int,
                 connect: Callable[[str], Any] | None = None, clock_ms: Callable[[], int] | None = None,
                 monotonic: Callable[[], float] | None = None, sleep: Callable[[float], Any] | None = None,
                 recv_timeout_s: float = 60.0) -> None:
        user_stream_url(environment, "")  # fail fast on an environment without a user stream
        self._client, self._journal, self._env = client, journal, environment
        self._symbols, self._start_ms = symbols, int(start_ms)
        self._state_dir = Path(state_dir)
        self._connect = connect
        self._clock_ms = clock_ms or (lambda: int(time.time() * 1000))
        self._monotonic = monotonic or time.monotonic
        self._sleep = sleep or asyncio.sleep
        self._recv_timeout_s = recv_timeout_s
        self.state: dict[str, Any] = {"environment": environment, "sessions": 0, "reconnects": 0,
                                      "connected": False, "last_message_at": None, "last_error": None,
                                      "last_backfill": None}

    def _write_status(self) -> None:
        self._state_dir.mkdir(parents=True, exist_ok=True)
        status = {**self.state, "fills_by_source": self._journal.fill_counts_by_source(),
                  "events": self._journal.event_count(), "parse_errors": self._journal.parse_errors(),
                  "updated_at": _iso(self._clock_ms())}
        (self._state_dir / "status.json").write_text(json.dumps(status, indent=2), encoding="utf-8")

    async def _open(self, url: str):
        if self._connect is not None:
            return self._connect(url)
        return await _websocket_connect(url)

    async def _session(self) -> None:
        key = await asyncio.to_thread(self._client.start_user_stream)
        now = self._clock_ms()
        latest = self._journal.latest_trade_ms()
        start = self._start_ms if latest is None else max(self._start_ms, latest - BACKFILL_OVERLAP_MS)
        symbols = set(self._symbols()) | self._journal.symbols()
        self.state["last_backfill"] = await asyncio.to_thread(
            backfill, self._client, self._journal, symbols, start_ms=start, end_ms=now, received_at=_iso(now))
        self._write_status()
        async with await self._open(user_stream_url(self._env, key)) as ws:
            self.state["connected"] = True
            self._write_status()
            last_keepalive = self._monotonic()
            while True:
                try:
                    async with asyncio.timeout(self._recv_timeout_s):
                        raw = await ws.recv()
                except TimeoutError:
                    raw = None
                if self._monotonic() - last_keepalive >= KEEPALIVE_S:
                    await asyncio.to_thread(self._client.keepalive_user_stream)
                    last_keepalive = self._monotonic()
                if raw is None:
                    self._write_status()  # an idle but healthy connection still refreshes ``updated_at``
                    continue
                received = _iso(self._clock_ms())
                self._journal.record_message(raw, received_at=received)
                self.state["last_message_at"] = received
                self._write_status()
                if '"listenKeyExpired"' in raw:
                    return

    async def run(self, *, max_sessions: int | None = None) -> None:
        backoff = 1.0
        while max_sessions is None or self.state["sessions"] < max_sessions:
            self.state["sessions"] += 1
            if self.state["sessions"] > 1:
                self.state["reconnects"] += 1
            try:
                await self._session()
                backoff = 1.0
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - every failure ends the session; the next one backfills
                self.state["last_error"] = f"{type(exc).__name__}: {exc}"[:300]
            self.state["connected"] = False
            self._write_status()
            if max_sessions is not None and self.state["sessions"] >= max_sessions:
                return
            await self._sleep(backoff)
            backoff = min(backoff * 2, 60.0)
