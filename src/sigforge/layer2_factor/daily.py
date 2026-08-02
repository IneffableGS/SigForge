from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from sigforge.layer1_data.models import SnapshotQuery
from sigforge.layer2_factor.registry import (
    compute_macro_news_sentiment,
    compute_news,
    compute_onchain,
    factor_ids_for_sets,
)
from sigforge.layer2_factor.store import FactorPanelStore

if TYPE_CHECKING:
    from sigforge.application.factory import SigForgeApp

logger = logging.getLogger(__name__)


def onchain_cache_path(app: SigForgeApp) -> Path:
    rel = app.settings.factor_lab.onchain_daily_cache
    p = Path(rel)
    if p.is_absolute():
        return p
    return app.data_dir / rel


def load_onchain_daily_cache(app: SigForgeApp) -> dict[str, dict[str, float]]:
    path = onchain_cache_path(app)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        raw = data.get("symbols") or {}
        return {str(k): dict(v) for k, v in raw.items()}
    except (json.JSONDecodeError, TypeError, ValueError):
        return {}


def save_onchain_daily_cache(app: SigForgeApp, cache: dict[str, dict[str, float]]) -> None:
    path = onchain_cache_path(app)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "cached_at": datetime.now(timezone.utc).isoformat(),
                "symbols": cache,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


async def run_daily_batch(
    app: SigForgeApp,
    store: FactorPanelStore,
    symbols: list[str],
    *,
    ts: str,
    exchange: str,
    timeframe: str,
    workers: int = 4,
) -> dict[str, dict[str, float]]:
    """日频批处理：链上 proxy + 新闻因子（macro 广播 + 币种计数）。"""
    import asyncio

    fl = app.settings.factor_lab
    macro_sym = fl.news_macro_symbol
    macro_snap = await app.hub.get_snapshot(
        SnapshotQuery(symbol=macro_sym, timeframe=timeframe, news_limit=20, ohlcv_limit=30),
        publish=False,
        require_min_bars=10,
    )
    macro_sentiment = compute_macro_news_sentiment(macro_snap)

    panel: dict[str, dict[str, float]] = {}
    onchain_cache: dict[str, dict[str, float]] = {}
    sem = asyncio.Semaphore(workers)
    wanted = set(factor_ids_for_sets(["onchain", "news"]))

    async def one(symbol: str) -> None:
        async with sem:
            try:
                snap = await app.hub.get_snapshot(
                    SnapshotQuery(symbol=symbol, timeframe=timeframe, news_limit=10, ohlcv_limit=30),
                    publish=False,
                    require_min_bars=10,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("daily batch skip %s: %s", symbol, exc)
                return

            factors: dict[str, float] = {}
            onchain = compute_onchain(snap)
            if onchain:
                onchain_cache[symbol] = onchain
                factors.update(onchain)
            factors.update(compute_news(symbol, snap, macro_sentiment=macro_sentiment))
            factors = {k: v for k, v in factors.items() if k in wanted}
            if factors:
                panel[symbol] = factors
                store.upsert_factors(
                    ts=ts,
                    exchange=exchange,
                    symbol=symbol,
                    factors=factors,
                    tier="daily",
                )

    await asyncio.gather(*(one(sym) for sym in symbols))
    if onchain_cache:
        save_onchain_daily_cache(app, onchain_cache)
    logger.info("daily factor batch symbols=%s macro=%.3f", len(panel), macro_sentiment)
    return panel
