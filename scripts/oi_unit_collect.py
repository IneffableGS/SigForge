"""OI-only research unit — minimal data collection (Gate fallback, bounded).

Collects ~180d of BTC-USDT perpetual OI(4h), funding(8h best-effort) and
OHLCV(1h) from Gate (Binance 451 in this environment), then writes an
immutable artifact set + sha256 manifest + dataset fingerprint under
data/oi_research_unit/. Research-only; never touches execution.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from sigforge.layer1_data.sources.funding_history import (
    GATE_API_BASE,
    _futures_symbol,
    _gate_futures_symbol,
    fetch_funding_history_with_source,
    fetch_open_interest_history_paginated,
    normalize_oi_period,
)

GATE = f"{GATE_API_BASE}/api/v4/futures/usdt"
OUT = Path("data/oi_research_unit")
SYM_FUT = _gate_futures_symbol("BTC/USDT")
END = datetime.now(timezone.utc)
START = END - timedelta(days=180)


async def _candles(contract: str, interval: str, start_s: int, end_s: int) -> list[dict]:
    # Gate rejects `limit` together with `from`/`to`; the server-side cap for a
    # from/to window is 2000 rows, so pagination below walks backward in 2000-row
    # windows without a client-side limit parameter.
    url = f"{GATE}/candlesticks"
    async with httpx.AsyncClient(timeout=25.0) as client:
        resp = await client.get(
            url,
            params={"contract": contract, "interval": interval, "from": start_s, "to": end_s},
        )
        resp.raise_for_status()
        return resp.json()


async def _gate_funding_paginated(
    contract: str, start_s: int, end_s: int, max_pages: int = 12
) -> list[tuple[int, float]]:
    """Gate funding_rate history (seconds timestamps), bounded backward pagination.

    The funding_rate endpoint retains ~180 days, rejects ``from`` older than that,
    and returns at most 500 rows per request when ``limit`` is combined with
    ``from``/``to``. Returns an ascending deduplicated ms series.
    """
    url = f"{GATE}/funding_rate"
    collected: dict[int, float] = {}
    cursor_s = end_s
    pages = 0
    while cursor_s > start_s and pages < max_pages:
        pages += 1
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.get(
                url,
                params={"contract": contract, "limit": 500, "from": start_s, "to": cursor_s},
            )
            resp.raise_for_status()
            rows = resp.json()
        if not isinstance(rows, list) or not rows:
            break
        window: list[tuple[int, float]] = []
        for row in rows:
            ts = int(row["t"]) * 1000
            if start_s * 1000 <= ts <= cursor_s * 1000:
                collected[ts] = float(row["r"])
                window.append((ts, float(row["r"])))
        if not window:
            break
        earliest = min(t for t, _ in window)
        cursor_s = (earliest // 1000) - 1
        await asyncio.sleep(0.2)
    return sorted(collected.items())


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


async def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    start_s = int(START.timestamp())
    end_s = int(END.timestamp())
    meta = {
        "unit": "oi-only",
        "symbol": "BTC/USDT",
        "venue": "binance_futures(451, unreachable) -> gate_futures",
        "interval_oi": "4h",
        "interval_funding": "8h",
        "interval_ohlcv": "1h",
        "window_start_utc": START.isoformat(),
        "window_end_utc": END.isoformat(),
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
    }

    # OI 4h paginated (~180d)
    oi_rows, oi_src = await fetch_open_interest_history_paginated(
        "BTC/USDT", period="4h",
        start_utc_ms=start_s * 1000,
        end_utc_ms=end_s * 1000,
        max_pages=40,
    )
    # Funding 8h: paginated Gate history (Binance 451 in this environment).
    funding_rows = await _gate_funding_paginated(SYM_FUT, start_s, end_s)
    fund_src = "gate_funding_rate:paginated"
    # OHLCV 1h via gate candles (server-side 2000-row from/to windows)
    candles: list[dict] = []
    cursor = end_s
    pages = 0
    while cursor > start_s and len(candles) < 5000 and pages < 8:
        pages += 1
        page = await _candles(SYM_FUT, "1h", start_s, cursor)
        if not isinstance(page, list) or not page:
            break
        candles.extend(page)
        earliest = min(int(c["t"]) for c in page)
        if earliest >= cursor:
            break
        cursor = earliest - 1
        await asyncio.sleep(0.2)

    # OHLCV candle timestamps are in seconds; convert ms for consistency
    ohlcv_norm = [
        {"ts_ms": int(c["t"]) * 1000, "open": float(c["o"]), "high": float(c["h"]),
         "low": float(c["l"]), "close": float(c["c"]), "volume": float(c["v"])}
        for c in candles
    ]
    ohlcv_norm.sort(key=lambda r: r["ts_ms"])

    (OUT / "oi_4h.jsonl").write_text(
        "".join(json.dumps({"ts_ms": t, "open_interest": v}) + "\n" for t, v in oi_rows),
        encoding="utf-8",
    )
    (OUT / "funding_8h.jsonl").write_text(
        "".join(json.dumps({"ts_ms": t, "funding_rate": r}) + "\n" for t, r in funding_rows),
        encoding="utf-8",
    )
    (OUT / "ohlcv_1h.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in ohlcv_norm),
        encoding="utf-8",
    )

    files = {p.name: {"sha256": _sha(OUT / p.name), "rows": None} for p in OUT.glob("*.jsonl")}
    for name in files:
        files[name]["rows"] = sum(1 for _ in (OUT / name).open(encoding="utf-8"))
    meta["files"] = files
    meta["oi_source"] = oi_src
    meta["funding_source"] = fund_src
    meta["oi_rows"] = len(oi_rows)
    meta["funding_rows"] = len(funding_rows)
    meta["ohlcv_rows"] = len(ohlcv_norm)
    meta["fingerprint"] = hashlib.sha256(
        json.dumps({k: v for k, v in files.items()}, sort_keys=True).encode("utf-8")
    ).hexdigest()
    (OUT / "manifest.json").write_text(
        json.dumps(meta, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(meta, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
