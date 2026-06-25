from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass

from sigforge.core.config.settings import AlphaSettings
from sigforge.layer1_data.models import SnapshotQuery
from sigforge.layer7_evolution.ledger import EvaluationLedger

BENCHMARK_SYMBOLS = {
    "btc_buy_hold": "BTC/USDT",
    "eth_buy_hold": "ETH/USDT",
    "zero": "",
}


@dataclass
class BenchmarkSummary:
    benchmark: str
    benchmark_symbol: str
    window_days: int
    live_count: int
    mean_live_alpha_bps: float | None
    benchmark_return_bps: float | None
    excess_alpha_bps: float | None
    message: str = ""


def _benchmark_symbol(settings: AlphaSettings) -> str:
    return BENCHMARK_SYMBOLS.get(settings.benchmark, "BTC/USDT")


def _live_alpha_rows(ledger: EvaluationLedger, *, limit: int = 500) -> list[dict]:
    with sqlite3.connect(ledger.db_path) as conn:
        rows = conn.execute(
            """
            SELECT payload, created_at FROM evaluation_entries
            WHERE kind = 'live_alpha'
            ORDER BY created_at ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    out: list[dict] = []
    for payload_json, created_at in rows:
        payload = json.loads(payload_json)
        payload["_created_at"] = created_at
        out.append(payload)
    return out


def summarize_live_alpha_from_ledger(ledger: EvaluationLedger) -> tuple[int, float | None]:
    rows = _live_alpha_rows(ledger)
    if not rows:
        return 0, None
    values = [float(r["alpha_bps"]) for r in rows if "alpha_bps" in r]
    if not values:
        return len(rows), None
    return len(rows), sum(values) / len(values)


async def compute_benchmark_return_bps(hub, symbol: str, *, bars: int = 30) -> float | None:
    if not symbol:
        return 0.0
    snapshot = await hub.get_snapshot(
        SnapshotQuery(symbol=symbol, ohlcv_limit=bars),
        publish=False,
    )
    ohlcv = snapshot.ohlcv
    if len(ohlcv) < 2:
        return None
    start = ohlcv[0].close
    end = ohlcv[-1].close
    if start <= 0:
        return None
    return (end / start - 1.0) * 10_000.0


async def build_benchmark_summary(
    ledger: EvaluationLedger,
    settings: AlphaSettings,
    hub,
    *,
    window_bars: int = 30,
) -> BenchmarkSummary:
    bench = settings.benchmark
    symbol = _benchmark_symbol(settings)
    count, mean_live = summarize_live_alpha_from_ledger(ledger)

    if bench == "zero":
        return BenchmarkSummary(
            benchmark=bench,
            benchmark_symbol=symbol,
            window_days=window_bars,
            live_count=count,
            mean_live_alpha_bps=mean_live,
            benchmark_return_bps=0.0,
            excess_alpha_bps=mean_live,
            message="benchmark disabled (zero)",
        )

    if count == 0:
        return BenchmarkSummary(
            benchmark=bench,
            benchmark_symbol=symbol,
            window_days=window_bars,
            live_count=0,
            mean_live_alpha_bps=None,
            benchmark_return_bps=None,
            excess_alpha_bps=None,
            message="no live_alpha samples",
        )

    benchmark_bps = await compute_benchmark_return_bps(hub, symbol, bars=window_bars)
    excess = None
    if mean_live is not None and benchmark_bps is not None:
        excess = mean_live - benchmark_bps

    return BenchmarkSummary(
        benchmark=bench,
        benchmark_symbol=symbol,
        window_days=window_bars,
        live_count=count,
        mean_live_alpha_bps=mean_live,
        benchmark_return_bps=benchmark_bps,
        excess_alpha_bps=excess,
    )


def enrich_live_alpha_benchmark_bps(
    ledger: EvaluationLedger,
    *,
    benchmark_bps: float,
) -> int:
    """Backfill benchmark_bps on live_alpha rows missing it; returns updated count."""
    updated = 0
    with sqlite3.connect(ledger.db_path) as conn:
        rows = conn.execute(
            "SELECT id, payload FROM evaluation_entries WHERE kind = 'live_alpha'",
        ).fetchall()
        for row_id, payload_json in rows:
            payload = json.loads(payload_json)
            if payload.get("benchmark_bps") is not None:
                continue
            payload["benchmark_bps"] = benchmark_bps
            alpha = float(payload.get("alpha_bps", 0.0))
            payload["excess_alpha_bps"] = alpha - benchmark_bps
            conn.execute(
                "UPDATE evaluation_entries SET payload = ? WHERE id = ?",
                (json.dumps(payload, ensure_ascii=False), row_id),
            )
            updated += 1
        conn.commit()
    return updated
