"""Shared Binance Data Vision download helpers (research universe and its data, HG-UNIVERSE-DISCOVERY-1105).

The same retrying GET, bucket listing, checksum-verified fetch and parallel download as
``scripts/research/holdout_backfill.py`` (whose copy stays as it is: it produced the frozen holdout data).
Every file is checked against its ``.CHECKSUM`` by ``binance_vision.verified_zip``.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Collection, Mapping
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sigforge.layer1_data.sources.binance_vision import LISTING_URL, FileMissing, verified_zip
from sigforge.layer1_data.sources.research_derivatives import is_settled

PERP = re.compile(r"^[A-Z0-9]+USDT$")


def http_get(url: str) -> tuple[int, bytes]:
    for attempt in range(6):
        try:
            with urllib.request.urlopen(url, timeout=60) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return 404, b""
            if attempt == 5:
                return exc.code, b""
        except Exception:  # noqa: BLE001 - flaky proxy; give up after six tries
            if attempt == 5:
                raise
        time.sleep(2 + 3 * attempt)
    raise AssertionError("unreachable")


def months(first: str, last: str) -> list[str]:
    out, y, m = [], int(first[:4]), int(first[5:7])
    while f"{y}-{m:02d}" <= last:
        out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def list_keys(prefix: str, get: Callable[[str], tuple[int, bytes]] = http_get) -> list[str]:
    keys: list[str] = []
    marker = ""
    while True:
        status, body = get(f"{LISTING_URL}?prefix={prefix}" + (f"&marker={marker}" if marker else ""))
        if status != 200:
            raise OSError(f"HTTP {status} listing {prefix}")
        text = body.decode("utf-8")
        page = re.findall(r"<Key>([^<]+)</Key>", text)
        keys.extend(page)
        if "<IsTruncated>true</IsTruncated>" not in text or not page:
            return keys
        marker = page[-1]


def open_db(path: Path, schema: str) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.executescript(schema)
    return conn


def _fetch(url: str, get: Callable[[str], tuple[int, bytes]]) -> tuple[str, bytes | None, str | None]:
    try:
        return url, verified_zip(get, url), None
    except FileMissing:
        return url, None, "MISSING"
    except Exception as exc:  # noqa: BLE001 - recorded per file
        return url, None, f"{type(exc).__name__}: {exc}"[:300]


def download(jobs: dict[str, tuple], workers: int, save, label: str,
             get: Callable[[str], tuple[int, bytes]] = http_get) -> dict[str, list]:
    """jobs: url -> key; ``save(key, body)`` stores one verified file (called on the caller's thread)."""
    report: dict[str, list] = {"missing": [], "errors": []}
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_fetch, url, get) for url in jobs]
        for fut in as_completed(futures):
            url, body, err = fut.result()
            if err == "MISSING":
                report["missing"].append(list(jobs[url]))
            elif err:
                report["errors"].append([*jobs[url], err])
            else:
                save(jobs[url], body)
            done += 1
            if done % 2000 == 0:
                print(f"{label}: {done}/{len(jobs)}", flush=True)
    print(f"{label}: {done}/{len(jobs)} done, {len(report['missing'])} missing, {len(report['errors'])} errors",
          flush=True)
    return report


def rest_gap_days(have_days: Mapping[str, Collection[str]], tried: Collection[tuple[str, str]], *,
                  today: date) -> dict[str, list[str]]:
    """symbol -> days inside its stored range that Data Vision never published (past the publication lag)
    and REST was not asked for yet. A market-wide gap (2026-10-28 in every um 1d file) shows up here."""
    out: dict[str, list[str]] = {}
    for sym, days in sorted(have_days.items()):
        if not days:
            continue
        lo, hi = date.fromisoformat(min(days)), date.fromisoformat(max(days))
        gaps = [d for d in ((lo + timedelta(days=i)).isoformat() for i in range((hi - lo).days + 1))
                if d not in days and (sym, d) not in tried and is_settled(d, today)]
        if gaps:
            out[sym] = gaps
    return out


def parse_rest_klines_1d(body: bytes, symbol: str, days: Collection[str]) -> list[tuple]:
    """``GET /fapi/v1/klines?interval=1d`` JSON -> ``(symbol, day, close, quote_volume)`` for ``days`` only, the
    row shape of ``binance_vision.parse_klines_1d``; a day Data Vision has is never taken from REST."""
    out = []
    for r in json.loads(body):
        day = datetime.fromtimestamp(int(r[0]) / 1000, tz=timezone.utc).date().isoformat()
        if day in days:
            out.append((symbol, day, float(r[4]), float(r[7])))
    return out
