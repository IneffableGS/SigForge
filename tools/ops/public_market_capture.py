"""Bounded, public-only USD-M observation. No app settings, account or outbound orders.

Use a NEW external directory per run. Keep the sum of runs within the owner's
shared budget. Only the initial bounded contiguous excerpt is for MarketTape.
raw.jsonl contains venue payloads with receipt time. With --rolling, raw-0..7.jsonl
are bounded slots. Read by segment number, never by filename or file mtime.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import time
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path
import httpx
import websockets
from websockets.exceptions import WebSocketException

SYMBOLS = ("BTCUSDT", "ETHUSDT")
MAX_BYTES = 128 * 1024**2  # per short run, reserving room for other tests
MAX_SECONDS = 900
ROLLING_SECONDS = 86400
SEGMENTS = 8
SEGMENT_BYTES = 8 * 1024**2
MIN_FREE_BYTES = 256 * 1024**2
TRADE_PERIOD = 0.75
TRADE_PERIOD_MIN = 0.20
TRADE_PERIOD_BURST = 0.35
OI_PERIOD = 10


def adaptive_trade_period(new_unique: int, *, gap_detected: bool) -> float:
    """Scale REST raw-trade polling interval down during high-velocity bursts (M01)."""
    if gap_detected or new_unique >= 500:
        return TRADE_PERIOD_MIN
    if new_unique >= 250:
        return TRADE_PERIOD_BURST
    return TRADE_PERIOD


def _percentile(samples: list[int], q: float) -> float | None:
    if not samples:
        return None
    ordered = sorted(samples)
    idx = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * q))))
    return float(ordered[idx])


def clock():
    return time.time_ns() // 1_000_000


def line(obj):
    return (json.dumps(obj, separators=(",", ":"), allow_nan=False) + "\n").encode()


class StopCapture(Exception):
    pass


async def rest(client, symbol, route):
    if route not in {"openInterest", "depth", "trades"} or symbol not in SYMBOLS:
        raise StopCapture("scope")
    url = f"https://fapi.binance.com/fapi/v1/{route}?symbol={symbol}"
    suffix = {"openInterest": "", "depth": "&limit=500", "trades": "&limit=1000"}[route]
    async with client.stream("GET", url + suffix) as response:
        if 300 <= response.status_code < 500:
            raise StopCapture(f"http_{response.status_code}")
        response.raise_for_status()
        body = bytearray()
        async for chunk in response.aiter_bytes():
            if len(body) + len(chunk) > 512 * 1024:
                raise StopCapture("response_size")
            body.extend(chunk)
        return json.loads(body)


def qty(v):
    if not isinstance(v, str) or len(v) > 40:
        raise ValueError("numeric type")
    n = Decimal(v)
    if not n.is_finite():
        raise ValueError("nonfinite")
    return n


def number(v):
    if type(v) is not int or not 0 < v < 2**53:
        raise ValueError("id/time")
    return v


class Book:
    """Exact absolute quantities. Never expose levels beyond the snapshot edges."""

    def __init__(self, snap):
        self.last = number(snap["lastUpdateId"])
        self.b, self.a = {}, {}
        self.apply(self.b, snap["bids"])
        self.apply(self.a, snap["asks"])
        if not self.b or not self.a:
            raise ValueError("empty")
        self.floor, self.ceiling = min(self.b), max(self.a)
        self.synced = False

    @classmethod
    def from_checkpoint(cls, state):
        book = cls(state)
        book.floor, book.ceiling = qty(state["floor"]), qty(state["ceiling"])
        if type(state["synced"]) is not bool or not 0 < book.floor < book.ceiling:
            raise ValueError("checkpoint")
        book.synced = state["synced"]
        return book

    @staticmethod
    def apply(side, levels):
        seen = set()
        for p, q in levels:
            k, size = qty(p), qty(q)
            if k in seen or k <= 0 or size < 0:
                raise ValueError("level")
            seen.add(k)
            if size:
                side[k] = [p, q]
            else:
                side.pop(k, None)

    def update(self, v):
        first, end, prev = map(number, (v["U"], v["u"], v["pu"]))
        if first > end or prev >= first:
            raise ValueError("range")
        if end < self.last or (end == self.last and self.synced):
            return None
        if prev != self.last and (self.synced or not first <= self.last <= end):
            raise ValueError("sequence")
        self.apply(self.b, v["b"])
        self.apply(self.a, v["a"])
        if len(self.b) + len(self.a) > 20000:
            raise ValueError("resnapshot")
        bids = [self.b[p] for p in sorted(self.b, reverse=True)[:10] if p >= self.floor]
        asks = [self.a[p] for p in sorted(self.a)[:10] if p <= self.ceiling]
        if min(len(bids), len(asks)) < 10 or qty(bids[0][0]) >= qty(asks[0][0]):
            raise ValueError("coverage")
        self.synced, self.last = True, end
        return dict(E=number(v["E"]), lastUpdateId=end, bids=bids, asks=asks)


def tape_book(symbol, book, prior):
    # Native U is not necessarily pu + 1. Emit only a normalized top-ten diff,
    # retaining the real end ID; native U/pu live in raw.jsonl.
    if not prior:
        return dict(s=symbol, e="snapshot", **book)

    def changes(k):
        old, new = dict(prior[k]), dict(book[k])
        return [[p, "0"] for p in old if p not in new] + [
            [p, q] for p, q in new.items() if old.get(p) != q
        ]

    prev = prior["lastUpdateId"]
    return dict(s=symbol, e="depthUpdate", E=book["E"], pu=prev, U=prev + 1,
                u=book["lastUpdateId"], b=changes("bids"), a=changes("asks"))


class Capture:
    def __init__(self, root, *, rolling=False):
        root = root.resolve()
        if root.is_relative_to(Path(__file__).resolve().parents[2]):
            raise StopCapture("repository")
        if shutil.disk_usage(next(p for p in root.parents if p.exists())).free < MIN_FREE_BYTES + MAX_BYTES:
            raise StopCapture("disk_headroom")
        root.mkdir(parents=True, exist_ok=False)
        self.root, self.start, self.total = root, clock(), 0
        self.state = {s: dict(status="SYNCING", trades=[], raw_trades=[]) for s in SYMBOLS}
        self.metrics = {s: Counter() for s in SYMBOLS}
        self.rows = {s: [] for s in SYMBOLS}
        self.bytes = Counter()
        self.closed = set()
        self.trade_id = {}
        self.trade_time = {}
        self.trade_gaps = {s: [] for s in SYMBOLS}
        self.agg_spans = {s: [] for s in SYMBOLS}
        self.head_clipped_aggs = Counter()
        self.book_ready_ms = {}
        self.latency_samples = {s: {"depth": [], "agg": [], "rest_trades": []} for s in SYMBOLS}
        self.next_trade_wait = {s: TRADE_PERIOD for s in SYMBOLS}
        self.rolling = rolling
        self.segment = 0
        self.books = {}
        self.identities = {}
        self.raw = self.open_segment() if rolling else (root / "raw.jsonl").open("xb")
        self.next_check = 0
        self.window = {s: [] for s in SYMBOLS}

    def open_segment(self):
        slot = self.root / f"raw-{self.segment % SEGMENTS}.jsonl"
        # Only rotate files produced in this newly created session directory.
        tmp = self.root / "segment.tmp"
        with tmp.open("xb") as stream:
            stream.write(line(dict(segment=self.segment, started_ms=clock(), kind="segment")))
            for s, book in self.books.items():
                # Restore the original coverage boundaries even after deleting an edge.
                snap = dict(lastUpdateId=book.last, bids=list(book.b.values()), asks=list(book.a.values()),
                            floor=str(book.floor), ceiling=str(book.ceiling), synced=book.synced)
                stream.write(line(dict(kind="checkpoint", symbol=s, data=snap)))
            if stream.tell() >= SEGMENT_BYTES:
                raise StopCapture("checkpoint_size")
        if slot.is_symlink() or (slot.exists() and self.identities.get(slot) != slot.stat().st_ino):
            raise StopCapture("foreign_slot")
        tmp.replace(slot)
        self.identities[slot] = slot.stat().st_ino
        return slot.open("ab")


    def record(self, s, kind, data):
        raw = line(dict(received_ms=clock(), symbol=s, kind=kind, data=data))
        if self.rolling and self.raw.tell() + len(raw) > SEGMENT_BYTES:
            self.raw.close()
            self.segment += 1
            self.raw = self.open_segment()
            if self.raw.tell() + len(raw) > SEGMENT_BYTES:
                raise StopCapture("record_size")
        if not self.rolling and self.total + len(raw) > MAX_BYTES - 6 * 1024**2:
            raise StopCapture("quota")
        self.total += self.raw.write(raw)
        self.metrics[s][kind] += 1

    def sample(self, s, item):
        if s in self.closed:
            return
        self.bytes[s] += len(line(item))
        if self.bytes[s] > 2 * 1024**2 or len(self.rows[s]) == 5000:
            self.closed.add(s)
        else:
            self.rows[s].append(item)

    def market(self, s, data):
        st, c = self.state[s], self.metrics[s]
        e, t = data["e"], number(data["E"])
        if e == "markPriceUpdate":
            qty(data["r"])
            if t > st.get("funding", {}).get("E", 0):
                st["funding"] = dict(E=t, r=data["r"], T=number(data["T"]))
            return
        if (e != "aggTrade" or type(data["m"]) is not bool
                or min(qty(data["p"]), qty(data["q"])) <= 0):
            raise ValueError("trade")
        recent = st["trades"]
        a = number(data["a"])
        if recent and a <= recent[0]["a"]:
            c["agg_duplicate"] += 1
            return
        if recent and (a != recent[0]["a"] + 1 or t < recent[0]["E"]):
            c["agg_break"] += 1
            self.closed.add(s)
            recent.clear()
        recent.insert(0, data)
        del recent[10:]
        # Record aggTrade raw-ID bounds [f, l] for reconciliation against raw trade gaps (never fabricating raw trades).
        if isinstance(data.get("f"), int) and isinstance(data.get("l"), int) and data["f"] <= data["l"]:
            spans = self.agg_spans[s]
            spans.append((data["f"], data["l"], str(data["q"]), t))
            if len(spans) > 20000:
                del spans[:10000]
            self._reconcile_gaps(s)
        lag = clock() - t
        if lag >= 0:
            buf = self.latency_samples[s]["agg"]
            buf.append(lag)
            if len(buf) > 5000:
                del buf[:2500]
        if self.rows[s]:
            self.sample(s, data)
        else:
            self.head_clipped_aggs[s] += 1
            c["agg_head_clipped"] += 1

    def _reconcile_gaps(self, s):
        """Cross-reference raw trade ID gaps against observed aggTrade [f, l] ranges without fabricating prints."""
        gaps = self.trade_gaps[s]
        spans = self.agg_spans[s]
        if not gaps or not spans:
            return
        for g in gaps:
            if g["status"] == "RECOVERED_FROM_EXCHANGE":
                continue
            lo, hi = g["start_id"], g["end_id"]
            overlapping = 0
            interior = 0
            interior_qty = Decimal("0")
            for f_id, l_id, q_str, _ts in spans:
                if l_id < lo or f_id > hi:
                    continue
                overlapping += 1
                if f_id >= lo and l_id <= hi:
                    interior += 1
                    interior_qty += Decimal(q_str)
            g["reconciled_agg_overlap"] = overlapping
            g["reconciled_agg_interior"] = interior
            g["reconciled_interior_qty"] = str(interior_qty)

    def poll(self, s, route, rows):
        c = self.metrics[s]
        if route == "openInterest":
            if rows["symbol"] != s or qty(rows["openInterest"]) < 0:
                raise ValueError("oi")
            t = number(rows["time"])
            if t > self.state[s].get("oi", {}).get("E", 0):
                self.state[s]["oi"] = dict(E=t, openInterest=rows["openInterest"])
            return
        new_unique = 0
        gap_seen = False
        latest_t = None
        for row in rows:
            i = number(row["id"])
            if i <= self.trade_id.get(s, 0):
                c["trade_overlap"] += 1
                continue
            if (min(qty(row["price"]), qty(row["qty"])) <= 0
                    or type(row["isBuyerMaker"]) is not bool):
                raise ValueError("bad trade")
            t = number(row["time"])
            latest_t = t
            prints = self.state[s]["raw_trades"]
            if prints and t < prints[0]["E"]:
                raise ValueError("raw_trade_time_regression")
            if s in self.trade_id:
                gap = i - self.trade_id[s] - 1
                c["trade_missing_ids"] += gap
                if gap:
                    gap_seen = True
                    c["trade_gap_events"] += 1
                    self.trade_gaps[s].append(
                        {
                            "start_id": self.trade_id[s] + 1,
                            "end_id": i - 1,
                            "missing_id_span": gap,
                            "prev_trade_ms": self.trade_time.get(s),
                            "next_trade_ms": t,
                            "detected_ms": clock(),
                            "status": "UNRECOVERABLE_PUBLIC_GAP",
                            "fabricated_from_agg": False,
                            "reconciled_agg_overlap": 0,
                            "reconciled_agg_interior": 0,
                            "reconciled_interior_qty": "0",
                        }
                    )
                    del self.trade_gaps[s][:-1000]
                    prints.clear()
            # REST supplies execution time only. Keep it separate from WS event time.
            prints.insert(0, dict(s=s, e="trade", E=t, t=i, p=row["price"], q=row["qty"], m=row["isBuyerMaker"]))
            del prints[10:]
            self.trade_id[s] = i
            self.trade_time[s] = t
            c["trade_unique"] += 1
            new_unique += 1
        if latest_t is not None:
            lag = clock() - latest_t
            if lag >= 0:
                buf = self.latency_samples[s]["rest_trades"]
                buf.append(lag)
                if len(buf) > 2000:
                    del buf[:1000]
        if gap_seen:
            self._reconcile_gaps(s)
        self.next_trade_wait[s] = adaptive_trade_period(new_unique, gap_detected=gap_seen)

    async def stream(self, s, route):
        name = s.lower()
        depth = route == "depth"
        path = (f"public/ws/{name}@depth" if depth else
                f"market/stream?streams={name}@aggTrade/{name}@markPrice@1s")
        state, c = self.state[s], self.metrics[s]
        async with websockets.connect("wss://fstream.binance.com/" + path, max_queue=64,
                                      max_size=524288, open_timeout=8, close_timeout=1) as ws:
            if depth:
                snap = await rest(self.client, s, "depth")
                if time.monotonic() >= self.deadline:
                    return
                self.record(s, "snapshot", snap)
                if snap.get("symbol", s) != s:
                    raise ValueError("snapshot")
                book = self.books[s] = Book(snap)
            while time.monotonic() < self.deadline:
                async with asyncio.timeout(6):
                    data = json.loads(await ws.recv())
                if time.monotonic() >= self.deadline:
                    return
                v = data if depth else data["data"]
                if v["s"] != s or v.get("st", 1) != 1:
                    raise ValueError("symbol")
                self.record(s, v["e"], v)
                if not depth:
                    self.market(s, v)
                    continue
                if v["e"] != "depthUpdate":
                    raise ValueError("depth")
                view = book.update(v)
                if not view:
                    c["old_depth"] += 1
                    continue
                prior = state.get("book")
                if prior and prior["E"] > view["E"]:
                    raise ValueError("regression")
                self.sample(s, tape_book(s, view, prior))
                if s not in self.book_ready_ms:
                    self.book_ready_ms[s] = view["E"]
                state.update(book=view, status="SYNCED")
                self.observe(s, view)
                c["applied"] += 1
                age_ms = clock() - view["E"]
                c["age_max_ms"] = max(c["age_max_ms"], age_ms)
                if age_ms >= 0:
                    buf = self.latency_samples[s]["depth"]
                    buf.append(age_ms)
                    if len(buf) > 5000:
                        del buf[:2500]

    async def collect(self, s, route):
        c = self.metrics[s]
        while time.monotonic() < self.deadline:
            try:
                if route in ("depth", "market"):
                    await self.stream(s, route)
                else:
                    started = time.monotonic()
                    rows = await rest(self.client, s, route)
                    if time.monotonic() >= self.deadline:
                        return
                    self.record(s, route, rows)
                    self.poll(s, route, rows)
                    period = OI_PERIOD if route == "openInterest" else self.next_trade_wait[s]
                    await asyncio.sleep(max(0, period - (time.monotonic() - started)))
            except (OSError, httpx.HTTPError, WebSocketException, ValueError, KeyError,
                    TypeError, InvalidOperation) as err:
                status = getattr(getattr(err, "response", None), "status_code", 0)
                if 400 <= status < 500:
                    raise StopCapture(f"ws_{status}") from err
                kind = str(err) if type(err) is ValueError else type(err).__name__
                c[f"{route}_error_{kind[:48]}"] += 1
                c[route + "_retry"] += 1
                if route == "depth":
                    self.books.pop(s, None)
                    self.window[s].clear()
                    if self.state[s].pop("book", None):
                        self.closed.add(s)
                    self.state[s]["status"] = "SYNCING"
                await asyncio.sleep(min(30, 2 ** min(5, c[route + "_retry"])))

    def observe(self, s, view):
        # First valid book in each UTC second. Never forward-fill a lost second.
        values = self.window[s]
        second = view["E"] // 1000
        if values and values[-1][0] == second:
            return
        bid, ask = (qty(view[k][0][0]) for k in ("bids", "asks"))
        buy, sell = (sum(qty(q) for _, q in view[k]) for k in ("bids", "asks"))
        values.append([second, float((bid + ask) / 2), float((buy - sell) / (buy + sell))])
        del values[:-61]

    def quality_summary(self):
        """Structured data coverage, gap reconciliation, head-clipping, and latency report (M01/M02)."""
        out = {}
        for s in SYMBOLS:
            self._reconcile_gaps(s)
            c = self.metrics[s]
            uniq = int(c["trade_unique"])
            miss = int(c["trade_missing_ids"])
            denom = uniq + miss
            lat = self.latency_samples[s]
            out[s] = {
                "raw_trade_unique": uniq,
                "raw_trade_missing_ids": miss,
                "raw_trade_coverage_ratio": round(uniq / denom, 6) if denom > 0 else None,
                "raw_trade_gap_count": len(self.trade_gaps[s]),
                "raw_trade_gaps": list(self.trade_gaps[s]),
                "raw_trade_complete": miss == 0 and uniq > 0,
                "fabricated_from_agg": False,
                "head_clipped_agg_trades": int(self.head_clipped_aggs[s]),
                "book_ready_ms": self.book_ready_ms.get(s),
                "depth_resync_count": int(c["depth_retry"]),
                "latency_ms": {
                    ch: {
                        "count": len(vals),
                        "p50": _percentile(vals, 0.50),
                        "p95": _percentile(vals, 0.95),
                        "max": float(max(vals)) if vals else None,
                    }
                    for ch, vals in lat.items()
                },
            }
        return out

    def publish(self, status):
        if status == "RUNNING":
            self.raw.flush()
            if time.monotonic() >= self.next_check:
                if shutil.disk_usage(self.root).free < MIN_FREE_BYTES or (self.root / "STOP").exists():
                    raise StopCapture("disk_or_operator_stop")
                self.next_check = time.monotonic() + 1
        quality = self.quality_summary()
        obj = dict(start_ms=self.start, updated_ms=clock(), symbols=self.state,
                   rolling=self.rolling, segment=self.segment, window=self.window,
                   status=status, counters=self.metrics, raw_bytes=self.total,
                   quality=quality)
        tmp = self.root / "live.tmp"
        tmp.write_bytes(line(obj))
        try:
            tmp.replace(self.root / "live.json")
        except PermissionError:
            if status != "RUNNING":
                raise
        if status != "RUNNING":
            (self.root / "quality.json").write_bytes(line(dict(status=status, symbols=quality)))

    async def run(self, seconds):
        status = "FAILED"
        self.deadline = time.monotonic() + seconds
        try:
            policy = dict(symbols=SYMBOLS, start_ms=self.start, seconds=seconds,
                          max_directory_bytes=MAX_BYTES, rolling=self.rolling,
                          slots=SEGMENTS if self.rolling else 1, segment_bytes=SEGMENT_BYTES if self.rolling else None,
                          trade_min_seconds=TRADE_PERIOD, oi_min_seconds=OI_PERIOD, stop_file="STOP",
                          min_disk_free=MIN_FREE_BYTES, source="Binance USD-M public REST + WS",
                          retention="temporary; recycle slots during session; review or expire files in 24h")
            (self.root / "session.json").write_bytes(line(policy))
            async with httpx.AsyncClient(timeout=7, follow_redirects=False, trust_env=False) as client, asyncio.TaskGroup() as group:
                self.client = client
                jobs = [group.create_task(self.collect(s, r)) for s in SYMBOLS
                        for r in ("depth", "market", "trades", "openInterest")]
                end = self.deadline
                while time.monotonic() < end:
                    self.publish("RUNNING")
                    await asyncio.sleep(min(.5, max(0, end - time.monotonic())))
                for j in jobs:
                    j.cancel()
            status = "STOPPED"
        finally:
            self.raw.close()
            for s, tape in self.rows.items():
                if tape:
                    # Merge independent WS channels by exchange event time.
                    tape.sort(key=lambda r: r["E"])
                    (self.root / (s + ".jsonl")).write_bytes(b"".join(map(line, tape)))
            self.publish(status)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--seconds", type=int, default=90)
    parser.add_argument("--rolling", action="store_true", help="8 rotating 8 MiB segments, at most 24 hours")
    args = parser.parse_args()
    limit = ROLLING_SECONDS if args.rolling else MAX_SECONDS
    if not 1 <= args.seconds <= limit or args.directory.resolve().is_relative_to(Path(__file__).resolve().parents[2]):
        parser.error(f"new external directory and 1..{limit} seconds required")
    asyncio.run(Capture(args.directory, rolling=args.rolling).run(args.seconds))
