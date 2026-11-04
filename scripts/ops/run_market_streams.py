"""Supervised collector for Binance USDT-M streams that have no free history.

One process, single instance (lock in data/market_streams/). Writes ONLY:
  data/market_streams/stream_1s.db      per-second bookTicker + aggTrade rows
  data/market_streams/liquidations.db   all-market forceOrder events (kept, not pruned: the
                                        only liquidation history, OI-38; data layer reads the last 24 h)
  data/market_streams/liquidations_bybit.db  Bybit allLiquidation events for the universe
                                        (kept, not pruned; research only, OI-36)
  data/market_streams/heartbeat.json    every 15 s, even without events
  data/market_streams/runs.ndjson       one line per start / reconnect / exit
  data/market_streams/collector.log     library warnings (liquidation listener)

Health (docs/research/2026-09-11-phase13-failure-postmortem.md), per connection
(each bookTicker shard and the aggTrade connection separately, the worst one
wins): reconnect when no event arrives
for 120 s; exit with code 3 after 600 s so the scheduled task restarts the process. A second start while one is alive exits 0.

Symbols: the 20 members of the crypto 20 index in force (data/universe/binance_index20_v1.json,
CHG-2026-11-013; all members since 2026-11-04 so the paper account can fill every H-LOWVOL-1W
position); without a valid contract for the current month the collector exits 3.

Usage:
    python scripts/ops/run_market_streams.py [--data-dir data] [--symbols BTCUSDT ETHUSDT]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import websockets

from sigforge.layer0_universe.crypto_index import IndexContractError, current_symbols
from sigforge.layer1_data.sources.liquidation.binance_ws import ensure_binance_liquidation_listener
from sigforge.layer1_data.sources.liquidation.rollup_store import LiquidationRollupStore
from sigforge.layer1_data.stream_accumulation import (
    STALE_AFTER_S,
    MarketStreamStore,
    SecondAggregator,
    parse_stream_message,
    stream_connections,
    shutdown_tasks,
    stream_health,
    worst_health,
)
from sigforge.runtime.single_instance import SingleInstanceLock

# v2 lists POL/USDT instead of the renamed MATIC/USDT (HG-AUDIT-1025-12).
HEARTBEAT_S = 15
BYBIT_LINEAR_WS = "wss://stream.bybit.com/v5/public/linear"
BYBIT_PING_S = 20
BYBIT_ARGS_PER_REQUEST = 10


def parse_bybit_liquidations(raw: str) -> list[dict]:
    """Bybit allLiquidation push -> events on the Binance forceOrder side convention.

    Bybit ``S`` is the liquidated *position* side ("Buy" = a long was liquidated,
    per the v5 docs); Binance forceOrder ``S`` is the liquidation *order* side
    (SELL closes a long). The store maps SELL to long liquidations, so Buy -> SELL.
    """
    try:
        msg = json.loads(raw)
    except ValueError:
        return []
    if not str(msg.get("topic", "")).startswith("allLiquidation."):
        return []
    out = []
    for d in msg.get("data") or []:
        try:
            side = {"Buy": "SELL", "Sell": "BUY"}[d["S"]]
            out.append({"symbol": d["s"], "side": side, "notional_usd": float(d["v"]) * float(d["p"]),
                        "event_ts_ms": int(d["T"])})
        except (KeyError, TypeError, ValueError):
            continue
    return out
FLUSH_LAG_S = 2  # write a second once it is this far in the past (late events)


def _now_ms() -> int:
    return int(time.time() * 1000)


def _append_run(root: Path, event: str, **extra) -> None:
    line = {"utc": datetime.now(timezone.utc).isoformat(), "event": event, "pid": os.getpid(), **extra}
    with (root / "runs.ndjson").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(line) + "\n")


def universe_symbols(data_dir: Path = Path("data"), *, now: datetime | None = None) -> list[str]:
    """The 20 members of the crypto 20 index in force (USDT-M perpetual symbols; CHG-2026-11-013).

    Raises ``IndexContractError`` without a valid contract for the current month: the
    collector then exits 3 instead of streaming a hand-written list.
    """
    return current_symbols(data_dir, part="members", perp=True, now=now)


class Collector:
    def __init__(self, symbols: list[str], root: Path) -> None:
        self.symbols = symbols
        self.root = root
        self.store = MarketStreamStore(root / "stream_1s.db")
        self.agg = SecondAggregator()
        self.urls = stream_connections(symbols)
        # last_book_ms / last_trade_ms: newest exchange event time; last_rx_ms: local
        # receive time per connection (health); reconnects: total and per connection
        self.state = {"pid": os.getpid(), "started_ms": _now_ms(), "last_book_ms": None,
                      "last_trade_ms": None, "last_event_ms": None,
                      "last_rx_ms": dict.fromkeys(self.urls), "reconnects": 0,
                      "reconnects_by_connection": dict.fromkeys(self.urls, 0),
                      "rows_written": 0, "symbols": symbols}

    def _log(self, event: str, **extra) -> None:
        _append_run(self.root, event, **extra)

    def _flush(self) -> None:
        rows = self.agg.flush(before_second=int(time.time()) - FLUSH_LAG_S)
        self.state["rows_written"] += self.store.upsert(rows)

    async def streams(self, name: str, url: str) -> None:
        backoff = 1.0
        while True:
            try:
                # websockets stops reading the socket once max_queue messages wait (default 16,
                # a fraction of a second of bookTicker traffic), so a client ping's pong
                # sat behind unread frames and keepalive timed out even at 60 s. Liveness is the
                # 120 s recv timeout below; Binance pings every 3 min and the library answers.
                # open_timeout 30 s: through the local proxy on a loaded host the TLS handshake
                # exceeded the 10 s default (2026-10-25 runs.ndjson).
                async with websockets.connect(url, ping_interval=None, max_queue=4096,
                                              open_timeout=30, max_size=2**22) as ws:
                    backoff = 1.0
                    last_flush = time.time()
                    while True:
                        # asyncio.timeout, not wait_for: on Python 3.11 wait_for can swallow a
                        # cancellation that races a completed recv (OI-54)
                        async with asyncio.timeout(STALE_AFTER_S):
                            raw = await ws.recv()
                        event = parse_stream_message(raw)
                        if event is not None:
                            self.agg.ingest(event)
                            self.state["last_event_ms"] = self.state["last_rx_ms"][name] = _now_ms()
                            self.state["last_book_ms" if event["kind"] == "book" else "last_trade_ms"] = event["ms"]
                        if time.time() - last_flush >= 1.0:
                            self._flush()
                            last_flush = time.time()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - reconnect, counted in the heartbeat
                self.state["reconnects"] += 1
                self.state["reconnects_by_connection"][name] += 1
                self._log("reconnect", connection=name, url=url.split("?")[0], error=f"{type(exc).__name__}: {exc}"[:300], backoff_s=backoff)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 60.0)

    async def bybit_liquidations(self) -> None:
        """Second venue for liquidations (research only; not part of the health rule)."""
        store = LiquidationRollupStore(self.root / "liquidations_bybit.db", retention_ms=None)
        topics = [f"allLiquidation.{s}" for s in self.symbols]
        backoff = 1.0
        while True:
            try:
                async with websockets.connect(BYBIT_LINEAR_WS, ping_interval=None, open_timeout=30) as ws:
                    for i in range(0, len(topics), BYBIT_ARGS_PER_REQUEST):
                        await ws.send(json.dumps({"op": "subscribe", "args": topics[i:i + BYBIT_ARGS_PER_REQUEST]}))
                    backoff = 1.0
                    last_ping = 0.0
                    while True:
                        if time.time() - last_ping >= BYBIT_PING_S:
                            await ws.send(json.dumps({"op": "ping"}))  # Bybit expects an application ping
                            last_ping = time.time()
                        # pongs arrive every BYBIT_PING_S, so silence means a dead link
                        async with asyncio.timeout(3 * BYBIT_PING_S):  # not wait_for (OI-54)
                            raw = await ws.recv()
                        for ev in parse_bybit_liquidations(raw):
                            store.record_event(**ev)
                            self.state["last_bybit_liquidation_ms"] = ev["event_ts_ms"]
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - reconnect, logged
                self.state["bybit_reconnects"] = self.state.get("bybit_reconnects", 0) + 1
                self._log("reconnect", connection="bybit_liquidation", error=f"{type(exc).__name__}: {exc}"[:300],
                          backoff_s=backoff)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 60.0)

    async def heartbeat(self) -> int:
        while True:
            await asyncio.sleep(HEARTBEAT_S)
            self._flush()
            now = _now_ms()
            health = worst_health(*(
                stream_health(last_event_ms=last, now_ms=now, started_ms=self.state["started_ms"])
                for last in self.state["last_rx_ms"].values()
            ))
            beat = {**self.state, "utc": datetime.now(timezone.utc).isoformat(), "health": health}
            (self.root / "heartbeat.json").write_text(json.dumps(beat, indent=2), encoding="utf-8")
            if health == "fatal":
                self._log("fatal_exit", health=health)
                return 3


async def main_async(symbols: list[str], root: Path) -> int:
    collector = Collector(symbols, root)
    collector._log("start", symbols=len(symbols), connections=list(collector.urls))
    listener = ensure_binance_liquidation_listener(db_path=str(root / "liquidations.db"), retention_ms=None)
    streams = [asyncio.create_task(collector.streams(name, url), name=name) for name, url in collector.urls.items()]
    streams.append(asyncio.create_task(collector.bybit_liquidations(), name="bybit_liquidations"))
    if listener is not None:
        listener.set_name("binance_liquidations")
        streams.append(listener)
    code = await collector.heartbeat()
    # Cancel every task before the loop closes (a SystemExit raised inside gather used to
    # leave them logging "Event loop is closed"). Bounded (OI-54): a task that swallows its
    # cancellation kept a fatal collector alive and writing for a day without a heartbeat,
    # so after the grace period the process ends hard and the scheduled task restarts it.
    def hard_exit(pending: list[str]) -> None:
        collector._log("shutdown_timeout", pending=pending, code=code)
        os._exit(code)

    await shutdown_tasks(streams, on_timeout=hard_exit)
    return code


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=Path, default=Path("data"))
    ap.add_argument("--symbols", nargs="+", default=None)
    ap.add_argument("--daemon", action="store_true",
                    help="supervised run (scheduled task): log and ignore Ctrl+C; stop with Stop-Process")
    args = ap.parse_args()
    root = args.data_dir / "market_streams"
    root.mkdir(parents=True, exist_ok=True)
    # The hidden console drops stderr; keep library warnings (e.g. liquidation
    # listener disconnects, which have no heartbeat of their own) on disk.
    logging.basicConfig(filename=root / "collector.log", level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    lock = SingleInstanceLock(root, runtime="market_streams")
    if not lock.acquire():
        print("market streams collector already running")
        return 0
    if args.daemon:
        # 2026-10-25: a supervised instance died with STATUS_CONTROL_C_EXIT from a
        # Ctrl+C of unknown origin on its hidden console, leaving no trace.
        # Installed before asyncio.run, which then keeps this handler.
        signal.signal(signal.SIGINT, lambda *_: _append_run(root, "sigint_ignored"))
    try:
        try:
            symbols = args.symbols or universe_symbols(args.data_dir)
        except IndexContractError as exc:
            _append_run(root, "index_contract_unavailable", detail=str(exc))
            print(f"crypto 20 index contract unavailable: {exc}")
            return 3
        return asyncio.run(main_async(symbols, root))
    except SystemExit as exc:
        return int(exc.code or 0)
    except BaseException as exc:
        _append_run(root, "exit", error=f"{type(exc).__name__}: {exc}"[:300])
        raise
    finally:
        lock.release()


if __name__ == "__main__":
    sys.exit(main())
