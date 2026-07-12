from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from sigforge.application.factory import SigForgeApp
from sigforge.core.config.settings import VolumePingSettings
from sigforge.layer1_data.models import DataKind, DataQuery, OHLCVBar
from sigforge.layer2_factor.volume_ping import VolumePingMetrics, compute_volume_ping

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class VolumePingRow:
    symbol: str
    metrics: VolumePingMetrics
    vol_24h_quote: float


async def _fetch_1m_bars(app: SigForgeApp, symbol: str, *, limit: int) -> list[OHLCVBar]:
    query = DataQuery(symbol=symbol, kind=DataKind.OHLCV, timeframe="1m", limit=limit)
    raw, _ = await app.hub.fetch_kind(query)
    if not raw:
        return []
    return [OHLCVBar(**row) for row in raw]


async def scan_symbol_volume_ping(
    app: SigForgeApp,
    symbol: str,
    *,
    vol_24h_quote: float,
    btc_price: float,
    settings: VolumePingSettings,
) -> VolumePingRow | None:
    if btc_price <= 0 or vol_24h_quote <= 0:
        return None
    try:
        bars = await _fetch_1m_bars(app, symbol, limit=settings.bars_1m + 1)
    except Exception as exc:  # noqa: BLE001
        logger.debug("volume_ping skip %s: %s", symbol, exc)
        return None
    if len(bars) < 5:
        return None
    metrics = compute_volume_ping(
        bars,
        vol_24h_quote=vol_24h_quote,
        btc_price=btc_price,
        settings=settings,
    )
    return VolumePingRow(symbol=symbol, metrics=metrics, vol_24h_quote=vol_24h_quote)


async def scan_universe_volume_ping(
    app: SigForgeApp,
    symbols: list[str],
    *,
    ticker_volumes: dict[str, float] | None = None,
    settings: VolumePingSettings | None = None,
    workers: int = 4,
) -> list[VolumePingRow]:
    """Scan symbols for 1h rolling volume pings; returns hits sorted by ping_count desc."""
    cfg = settings or (app.settings.factor_lab.volume_ping if app.settings else VolumePingSettings())
    if not cfg.enabled:
        return []

    volumes = ticker_volumes or {}
    anchor = app.settings.factor_lab.graph.anchor_symbol if app.settings else "BTC/USDT"
    btc_price = 0.0
    try:
        btc_bars = await _fetch_1m_bars(app, anchor, limit=2)
        if btc_bars:
            btc_price = btc_bars[-1].close
    except Exception as exc:  # noqa: BLE001
        logger.warning("volume_ping btc price fetch failed: %s", exc)
        return []

    sem = asyncio.Semaphore(max(1, workers))

    async def one(sym: str) -> VolumePingRow | None:
        async with sem:
            vol_24h = volumes.get(sym, 0.0)
            if vol_24h <= 0:
                return None
            return await scan_symbol_volume_ping(
                app,
                sym,
                vol_24h_quote=vol_24h,
                btc_price=btc_price,
                settings=cfg,
            )

    results = await asyncio.gather(*(one(sym) for sym in symbols))
    hits = [row for row in results if row is not None and row.metrics.ping_count > 0]
    hits.sort(key=lambda r: (r.metrics.ping_count, r.metrics.net_vol_1h_pct), reverse=True)
    return hits


def format_volume_ping_report(rows: list[VolumePingRow], *, limit: int = 15) -> str:
    if not rows:
        return "volume_ping: (no hits)"
    lines = ["volume_ping hits:"]
    for row in rows[:limit]:
        m = row.metrics
        tag = m.alert_level.upper() if m.alert_level != "none" else "—"
        lines.append(
            f"  {row.symbol:18} pings={m.ping_count:2d} net_1h={m.net_vol_1h_pct:+.2f}% "
            f"net_btc={m.net_vol_btc_1h:+.2f} [{tag}]"
        )
    if len(rows) > limit:
        lines.append(f"  … +{len(rows) - limit} more")
    return "\n".join(lines)
