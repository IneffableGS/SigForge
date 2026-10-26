"""Research-only forward collector for Binance USDT-M Futures data layer data.

Public streams only. Never imports execution/OMS/Layer5; never places orders;
never touches production runtime. Raw events are persisted as JSONL daily
partitions under data/microstructure_research/raw/futures/.

Streams (official):
  wss://fstream.binance.com/public/stream?streams=...
  BTCUSDT@bookTicker  /  BTCUSDT@trade  (USDT-M futures)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import websockets

try:  # package import under `python -m`
    from .health import CollectorHealth, STALE_AFTER_SEC
except ImportError:  # direct-file load in tests
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from health import CollectorHealth, STALE_AFTER_SEC  # type: ignore

ROOT = Path(__file__).resolve().parents[3]
OUT_ROOT = ROOT / "data/microstructure_research/raw/futures"
STREAM_BASE = "wss://fstream.binance.com/public/stream"
SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT")
MARKET = "usdt-m-futures"


def _dt(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc).isoformat()


def parse_event(raw: str | dict, local_ms: int) -> dict[str, Any] | None:
    """Normalize one raw WS event or reject it (None => rejected)."""
    try:
        msg = json.loads(raw) if isinstance(raw, str) else raw
        data = msg.get("data") if isinstance(msg.get("data"), dict) else msg
    except (json.JSONDecodeError, AttributeError, TypeError):
        return None
    etype = data.get("e")
    symbol = data.get("s")
    if symbol not in SYMBOLS:
        return None
    if etype == "bookTicker":
        try:
            u = int(data["u"])
            bid = float(data["b"])
            bid_qty = float(data["B"])
            ask = float(data["a"])
            ask_qty = float(data["A"])
            event_ms = int(data["E"])
            tx_ms = int(data.get("T", event_ms))
        except (KeyError, TypeError, ValueError):
            return None
        if not (bid > 0 and ask > 0 and bid <= ask and bid_qty >= 0 and ask_qty >= 0):
            return None
        return {
            "event_id": f"futures|bbo|{symbol}|{u}",
            "symbol": symbol,
            "market": MARKET,
            "event_type": "bbo",
            "exchange_event_time_ms": event_ms,
            "transaction_time_ms": tx_ms,
            "local_receive_time_ms": local_ms,
            "update_id": u,
            "trade_id": None,
            "bid_price": bid,
            "bid_qty": bid_qty,
            "ask_price": ask,
            "ask_qty": ask_qty,
            "price": None,
            "quantity": None,
            "maker_flag": None,
        }
    if etype == "trade":
        try:
            t = int(data["t"])
            price = float(data["p"])
            qty = float(data["q"])
            event_ms = int(data["T"])
            maker = bool(data.get("m", False))
        except (KeyError, TypeError, ValueError):
            return None
        if price <= 0 or qty <= 0:
            return None
        return {
            "event_id": f"futures|trade|{symbol}|{t}",
            "symbol": symbol,
            "market": MARKET,
            "event_type": "trade",
            "exchange_event_time_ms": event_ms,
            "transaction_time_ms": event_ms,
            "local_receive_time_ms": local_ms,
            "update_id": None,
            "trade_id": t,
            "bid_price": None,
            "bid_qty": None,
            "ask_price": None,
            "ask_qty": None,
            "price": price,
            "quantity": qty,
            "maker_flag": maker,
        }
    return None


class DailyJsonlStore:
    """Daily partitioned JSONL storage with per-partition idempotency scan."""

    def __init__(self, root: Path = OUT_ROOT) -> None:
        self.root = Path(root)
        self.seen: set[str] = set()
        self.duplicate_count = 0
        self.rejected_count = 0
        self.persisted_count = 0
        self._current = None
        self._handle = None

    def _path_for(self, rec: dict) -> Path:
        day = _dt(rec["exchange_event_time_ms"])[:10]
        return (
            self.root
            / rec["symbol"]
            / day
            / f"{rec['event_type']}.jsonl"
        )

    def _load_seen(self, path: Path) -> None:
        if not path.exists():
            return
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                try:
                    obj = json.loads(line)
                    self.seen.add(obj["event_id"])
                except (json.JSONDecodeError, KeyError):
                    continue

    def is_known(self, event_id: str) -> bool:
        return event_id in self.seen

    def write(self, rec: dict) -> None:
        path = self._path_for(rec)
        if self.is_known(rec["event_id"]):
            self.duplicate_count += 1
            return
        if self._current != path:
            if self._handle is not None:
                self._handle.flush()
                self._handle.close()
            path.parent.mkdir(parents=True, exist_ok=True)
            self._load_seen(path)
            if self.is_known(rec["event_id"]):
                self.duplicate_count += 1
                self._current = path
                return
            self._handle = path.open("a", encoding="utf-8")
            self._current = path
        assert self._handle is not None
        self._handle.write(json.dumps(rec, sort_keys=True) + "\n")
        self.seen.add(rec["event_id"])
        self.persisted_count += 1

    def close(self) -> None:
        if self._handle is not None:
            self._handle.flush()
            self._handle.close()
            self._handle = None

    def flush(self) -> None:
        """Durability: bound data loss when the host is killed abruptly."""
        if self._handle is not None:
            self._handle.flush()
            os.fsync(self._handle.fileno())


def build_url() -> str:
    streams = "/".join(
        f"{s.lower()}@{st}" for s in SYMBOLS for st in ("bookTicker", "trade")
    )
    return f"{STREAM_BASE}?streams={streams}"


async def run_collector(
    *,
    seconds: int | None = None,
    output_root: Path = OUT_ROOT,
    heartbeat_path: Path | None = None,
) -> dict[str, Any]:
    store = DailyJsonlStore(output_root)
    start = time.monotonic()
    health = CollectorHealth()
    stats = {
        "received": 0,
        "persisted": 0,
        "duplicates": 0,
        "rejected": 0,
        "reconnects": 0,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "ended_at": None,
        "last_event_time_ms": None,
        "fatal": None,
    }
    reconnect = 0
    last_hb = time.monotonic()
    if heartbeat_path is not None:
        heartbeat_path.parent.mkdir(parents=True, exist_ok=True)

    def write_heartbeat(*, connected: bool) -> None:
        if heartbeat_path is None:
            return
        snap = health.snapshot(now=time.monotonic(), connected=connected)
        hb = {
            "pid": __import__("os").getpid(),
            "process_start": stats["started_at"],
            "uptime_sec": round(time.monotonic() - start, 1),
            "received_count": stats["received"],
            "persisted_count": store.persisted_count,
            "duplicate_count": store.duplicate_count,
            "rejected_count": stats["rejected"],
            **snap,
        }
        heartbeat_path.write_text(json.dumps(hb, indent=2), encoding="utf-8")

    write_heartbeat(connected=False)
    while True:
        try:
            async with websockets.connect(
                build_url(), ping_interval=20, close_timeout=10
            ) as ws:
                write_heartbeat(connected=True)
                while True:
                    try:
                        raw = await asyncio.wait_for(ws.recv(), timeout=30)
                    except asyncio.TimeoutError:
                        now = time.monotonic()
                        store.flush()
                        health.observe_writer(
                            now=now,
                            received=stats["received"],
                            persisted=store.persisted_count,
                        )
                        snap = health.snapshot(now=now, connected=True)
                        write_heartbeat(connected=True)
                        if snap["fatal"]:
                            raise _Fatal(snap["fatal_reason"] or "fatal")
                        if now - (health.last_event_monotonic or now) > STALE_AFTER_SEC:
                            raise _StaleReconnect(snap["fatal_reason"] or "stale")
                        if seconds is not None and now - start >= seconds:
                            raise _Stop
                        continue
                    local_ms = int(time.time() * 1000)
                    stats["received"] += 1
                    rec = parse_event(raw, local_ms)
                    if rec is None:
                        stats["rejected"] += 1
                        continue
                    store.write(rec)
                    now = time.monotonic()
                    health.observe_event(
                        now=now, exchange_ms=rec["exchange_event_time_ms"]
                    )
                    health.observe_writer(
                        now=now,
                        received=stats["received"],
                        persisted=store.persisted_count,
                    )
                    stats["last_event_time_ms"] = rec["exchange_event_time_ms"]
                    if heartbeat_path is not None and now - last_hb >= 30:
                        store.flush()
                        write_heartbeat(connected=True)
                        last_hb = now
                    if seconds is not None and now - start >= seconds:
                        raise _Stop
        except _Stop:
            break
        except _Fatal as exc:
            store.close()
            stats["fatal"] = str(exc)
            write_heartbeat(connected=False)
            break
        except _StaleReconnect:
            reconnect += 1
            stats["reconnects"] = reconnect
            health.note_reconnect()
            write_heartbeat(connected=False)
            await asyncio.sleep(2)
            if seconds is not None and time.monotonic() - start >= seconds:
                break
        except Exception as exc:  # noqa: BLE001 - reconnect, never silent
            reconnect += 1
            stats["reconnects"] = reconnect
            health.note_reconnect()
            write_heartbeat(connected=False)
            await asyncio.sleep(2)
            if seconds is not None and time.monotonic() - start >= seconds:
                break
    store.close()
    health.observe_writer(
        now=time.monotonic(),
        received=stats["received"],
        persisted=store.persisted_count,
    )
    write_heartbeat(connected=False)
    stats.update(
        {
            "persisted": store.persisted_count,
            "duplicates": store.duplicate_count,
            "rejected": store.rejected_count,
            "ended_at": datetime.now(timezone.utc).isoformat(),
            "health": health.snapshot(now=time.monotonic(), connected=False),
        }
    )
    return stats


class _Stop(Exception):
    pass


class _StaleReconnect(Exception):
    pass


class _Fatal(Exception):
    pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DATA COLLECTION ONLY")
    parser.add_argument("--seconds", type=int, default=None)
    parser.add_argument("--output", default=str(OUT_ROOT))
    parser.add_argument(
        "--heartbeat",
        default=str(ROOT / "data/microstructure_research/health/heartbeat.json"),
    )
    args = parser.parse_args(argv)
    stats = asyncio.run(
        run_collector(
            seconds=args.seconds,
            output_root=Path(args.output),
            heartbeat_path=Path(args.heartbeat),
        )
    )
    print(json.dumps(stats, indent=2))
    return 2 if stats.get("fatal") else 0


if __name__ == "__main__":
    raise SystemExit(main())
