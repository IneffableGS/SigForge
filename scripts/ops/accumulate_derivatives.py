"""Daily accumulation of perishable Binance futures series (data only, no decisions).

Open interest, taker buy/sell ratio and global long/short account ratio (5m) are
kept by Binance for ~30 days only; this job stores them before they expire, plus
funding rates. Idempotent: reruns resume after the newest stored point.

Writes ONLY:
  data/derivatives_history.db
  data/derivatives_accumulation_status.json
  data/derivatives_accumulation.ndjson (one line per run)

Exit codes: 0 = every series of every symbol ok, 2 = partial failure, 3 = nothing ok.

Usage:
    python scripts/ops/accumulate_derivatives.py [--data-dir data] [--symbols BTCUSDT ETHUSDT]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx

from sigforge.layer1_data.derivative_accumulation import (
    DerivativeHistoryStore,
    accumulate_symbol,
)
from sigforge.layer0_universe.crypto_index import collection_symbols
from sigforge.layer1_data.http_client import market_data_http_client

FAPI = "https://fapi.binance.com"
# v2 lists POL/USDT instead of the renamed MATIC/USDT (HG-AUDIT-1025-12).
PAUSE_S = 0.3
# CHG-2026-11-056: read-only public data, so a dropped connection is retried (an HTTP error is not); behind a TUN
# proxy the first request of a run failed with ConnectError and lost that symbol's series for the run
FETCH_RETRY_DELAYS_S = (1.5, 3.0, 6.0)


async def get_json(client, url: str, params: dict) -> list[dict]:
    for delay in (*FETCH_RETRY_DELAYS_S, None):
        try:
            resp = await client.get(url, params=params)
            break
        except httpx.TransportError:
            if delay is None:
                raise
            await asyncio.sleep(delay)
    resp.raise_for_status()
    data = resp.json()
    if not isinstance(data, list):
        raise RuntimeError(f"unexpected response: {str(data)[:200]}")
    return data


def universe_symbols(data_dir: Path = Path("data"), *, now: datetime | None = None) -> list[str]:
    """Collection set of the crypto 20 index in force (members + watch band, as USDT-M perpetual
    symbols; CHG-2026-11-013) plus the universe v2 symbols the amended derivative units are
    still evaluated on. Raises ``IndexContractError`` without a valid contract.
    """
    return collection_symbols(data_dir, perp=True, now=now)


async def run(symbols: list[str], data_dir: Path) -> dict:
    store = DerivativeHistoryStore(data_dir / "derivatives_history.db")
    now_ms = int(time.time() * 1000) // 300_000 * 300_000

    async with market_data_http_client(timeout=20.0) as client:
        async def fetch_json(path: str, params: dict) -> list[dict]:
            data = await get_json(client, f"{FAPI}{path}", params)
            await asyncio.sleep(PAUSE_S)
            return data

        results = []
        for symbol in symbols:
            results.append(
                await accumulate_symbol(symbol, store=store, fetch_json=fetch_json, now_ms=now_ms)
            )
    return {"now_ms": now_ms, "results": results}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=Path, default=Path("data"))
    ap.add_argument("--symbols", nargs="+", default=None)
    args = ap.parse_args()

    started = datetime.now(timezone.utc)
    symbols: list[str] = list(args.symbols or [])
    try:
        symbols = symbols or universe_symbols(args.data_dir)  # IndexContractError -> exit 3, recorded
        outcome = asyncio.run(run(symbols, args.data_dir))
        checks = [
            part["ok"]
            for res in outcome["results"]
            for part in [*res["series"].values(), res["funding"]]
        ]
        exit_code = 0 if all(checks) else (3 if not any(checks) else 2)
        record = {"results": outcome["results"], "now_ms": outcome["now_ms"]}
    except Exception as exc:  # noqa: BLE001 - recorded, never silent
        exit_code = 3
        record = {"error": f"{type(exc).__name__}: {exc}"}

    status = {
        "schema_version": 1,
        "run_id": str(uuid.uuid4()),
        "started_utc": started.isoformat(),
        "finished_utc": datetime.now(timezone.utc).isoformat(),
        "exit_code": exit_code,
        "symbols": symbols,
        **record,
    }
    args.data_dir.mkdir(parents=True, exist_ok=True)
    (args.data_dir / "derivatives_accumulation_status.json").write_text(
        json.dumps(status, indent=2), encoding="utf-8"
    )
    with (args.data_dir / "derivatives_accumulation.ndjson").open("a", encoding="utf-8") as log:
        log.write(json.dumps({k: status[k] for k in ("run_id", "started_utc", "finished_utc", "exit_code")}
                             | {"failures": [
                                 f"{r['symbol']}:{name}"
                                 for r in record.get("results", [])
                                 for name, part in [*r["series"].items(), ("funding", r["funding"])]
                                 if not part["ok"]]}) + "\n")
    print(f"derivatives accumulation exit={exit_code}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
