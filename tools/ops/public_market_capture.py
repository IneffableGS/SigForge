"""Short-lived, public-only USDⓈ-M observation. No app settings, account or outbound orders.

Use a NEW external directory per run. Keep the sum of runs within the owner's
shared budget. Only the initial bounded contiguous excerpt is for MarketTape.
raw.jsonl contains original payloads with local receive time for diagnostics.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import time
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, build_opener

import websockets
from websockets.exceptions import WebSocketException

SYMBOLS = ("BTCUSDT", "ETHUSDT")
MAX_BYTES = 128 * 1024**2  # per short run, reserving room for other tests
MAX_SECONDS = 900


def clock():
    return time.time_ns() // 1_000_000


def line(obj):
    return (json.dumps(obj, separators=(",", ":"), allow_nan=False) + "\n").encode()


class StopCapture(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise StopCapture("redirect")


def rest(symbol, route):
    assert route in {"openInterest", "depth", "trades"} and symbol in SYMBOLS
    url = f"https://fapi.binance.com/fapi/v1/{route}?symbol={symbol}"
    try:
        suffix = {"openInterest": "", "depth": "&limit=500", "trades": "&limit=1000"}[route]
        with build_opener(NoRedirect()).open(url + suffix, timeout=7) as r:
            return json.loads(r.read(512 * 1024))
    except HTTPError as exc:
        if 400 <= exc.code < 500:
            raise StopCapture(f"http_{exc.code}") from exc
        raise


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
    def __init__(self, root):
        root.mkdir(parents=True, exist_ok=False)
        self.root, self.start, self.total = root, clock(), 0
        self.state = {s: dict(status="SYNCING", trades=[], raw_trades=[]) for s in SYMBOLS}
        self.metrics = {s: Counter() for s in SYMBOLS}
        self.rows = {s: [] for s in SYMBOLS}
        self.bytes = Counter()
        self.closed = set()
        self.trade_id = {}
        self.raw = (root / "raw.jsonl").open("xb")

    def record(self, s, kind, data):
        raw = line(dict(received_ms=clock(), symbol=s, kind=kind, data=data))
        if self.total + len(raw) > MAX_BYTES - 6 * 1024**2:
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
        if self.rows[s]:
            self.sample(s, data)

    def poll(self, s, route, rows):
        c = self.metrics[s]
        if route == "openInterest":
            if rows["symbol"] != s or qty(rows["openInterest"]) < 0:
                raise ValueError("oi")
            t = number(rows["time"])
            if t > self.state[s].get("oi", {}).get("E", 0):
                self.state[s]["oi"] = dict(E=t, openInterest=rows["openInterest"])
            return
        for row in rows:
            i = number(row["id"])
            if i <= self.trade_id.get(s, 0):
                c["trade_overlap"] += 1
                continue
            if (min(qty(row["price"]), qty(row["qty"])) <= 0
                    or type(row["isBuyerMaker"]) is not bool):
                raise ValueError("bad trade")
            t = number(row["time"])
            prints = self.state[s]["raw_trades"]
            if prints and t < prints[0]["E"]:
                raise ValueError("raw_trade_time_regression")
            if s in self.trade_id:
                gap = i - self.trade_id[s] - 1
                c["trade_missing_ids"] += gap
                if gap:
                    prints.clear()
            # REST supplies execution time only. Keep it separate from WS event time.
            prints.insert(0, dict(s=s, e="trade", E=t, t=i, p=row["price"], q=row["qty"], m=row["isBuyerMaker"]))
            del prints[10:]
            self.trade_id[s] = i
            c["trade_unique"] += 1

    async def stream(self, s, route):
        name = s.lower()
        depth = route == "depth"
        path = (f"public/ws/{name}@depth" if depth else
                f"market/stream?streams={name}@aggTrade/{name}@markPrice@1s")
        state, c = self.state[s], self.metrics[s]
        async with websockets.connect("wss://fstream.binance.com/" + path, max_queue=64,
                                      max_size=524288, open_timeout=8, close_timeout=1) as ws:
            if depth:
                snap = await asyncio.to_thread(rest, s, "depth")
                self.record(s, "snapshot", snap)
                if snap.get("symbol", s) != s:
                    raise ValueError("snapshot")
                book = Book(snap)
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
                state.update(book=view, status="SYNCED")
                c["applied"] += 1
                c["age_max_ms"] = max(c["age_max_ms"], clock() - view["E"])

    async def collect(self, s, route):
        c = self.metrics[s]
        while time.monotonic() < self.deadline:
            try:
                if route in ("depth", "market"):
                    await self.stream(s, route)
                else:
                    rows = await asyncio.to_thread(rest, s, route)
                    if time.monotonic() >= self.deadline:
                        return
                    self.record(s, route, rows)
                    self.poll(s, route, rows)
                    await asyncio.sleep(10 if route == "openInterest" else 1.5)
            except (OSError, WebSocketException, ValueError, KeyError,
                    TypeError, InvalidOperation) as err:
                status = getattr(getattr(err, "response", None), "status_code", 0)
                if 400 <= status < 500:
                    raise StopCapture(f"ws_{status}") from err
                kind = str(err) if type(err) is ValueError else type(err).__name__
                c[f"{route}_error_{kind[:48]}"] += 1
                c[route + "_retry"] += 1
                if route == "depth":
                    if self.state[s].pop("book", None):
                        self.closed.add(s)
                    self.state[s]["status"] = "SYNCING"
                await asyncio.sleep(min(30, 2 ** min(5, c[route + "_retry"])))

    def publish(self, status):
        obj = dict(start_ms=self.start, updated_ms=clock(), symbols=self.state,
                   status=status, counters=self.metrics, raw_bytes=self.total)
        tmp = self.root / "live.tmp"
        tmp.write_bytes(line(obj))
        try:
            tmp.replace(self.root / "live.json")
        except PermissionError:
            if status != "RUNNING":
                raise

    async def run(self, seconds):
        status = "FAILED"
        self.deadline = time.monotonic() + seconds
        try:
            async with asyncio.TaskGroup() as group:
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
    args = parser.parse_args()
    if not 1 <= args.seconds <= MAX_SECONDS or args.directory.resolve().is_relative_to(Path(__file__).resolve().parents[2]):
        parser.error("new external directory and 1..900 seconds required")
    asyncio.run(Capture(args.directory).run(args.seconds))
