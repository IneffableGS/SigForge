from __future__ import annotations

from typing import TYPE_CHECKING

from sigforge.layer1_data.models import MarketSnapshot, SnapshotQuery

if TYPE_CHECKING:
    from sigforge.core.config.settings import SigForgeSettings
    from sigforge.layer1_data.hub import MarketDataHub


def resolve_min_ohlcv_bars(settings: SigForgeSettings | None = None) -> int:
    return settings.min_ohlcv_bars if settings else 10


class InsufficientMarketDataError(RuntimeError):
    """Raised when OHLCV is too sparse to run forecast-to-decision layers analysis safely."""

    def __init__(
        self,
        message: str,
        *,
        symbol: str,
        ohlcv_bars: int,
        min_bars: int,
        details: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.symbol = symbol
        self.ohlcv_bars = ohlcv_bars
        self.min_bars = min_bars
        self.details = details or {}


def require_tradeable_snapshot(snapshot: MarketSnapshot, *, min_bars: int = 10) -> None:
    """Abort analyze/trade when market bars are missing (prevents decisions on empty data)."""
    bars = len(snapshot.ohlcv or [])
    if bars >= min_bars:
        return

    sources = snapshot.metadata.get("sources") or {}
    ohlcv_meta = sources.get("ohlcv") if isinstance(sources, dict) else {}
    if not isinstance(ohlcv_meta, dict):
        ohlcv_meta = {}

    hint = ohlcv_meta.get("fallback_errors") or ohlcv_meta.get("error")
    msg = (
        f"行情数据不足：{snapshot.symbol} 仅 {bars} 根 K 线，至少需要 {min_bars} 根。"
        " 请检查网络/Binance 可达性，或稍后重试。"
    )
    hint_text = str(hint) if hint else ""
    if "451" in hint_text:
        msg += (
            " Binance 返回 HTTP 451（地区限制）。"
            " 现货 K 线可设置 BINANCE_SPOT_API_BASE=https://data-api.binance.vision；"
            " 合约 funding/OI 等 fapi 接口仍需代理或 VPN。"
        )
    if hint:
        msg = f"{msg} (source_errors={hint})"

    raise InsufficientMarketDataError(
        msg,
        symbol=snapshot.symbol,
        ohlcv_bars=bars,
        min_bars=min_bars,
        details={"ohlcv_meta": ohlcv_meta},
    )


async def fetch_tradeable_snapshot(
    hub: MarketDataHub,
    query: SnapshotQuery,
    *,
    min_bars: int | None = None,
    settings: SigForgeSettings | None = None,
    trace_id: str | None = None,
    publish: bool = True,
) -> MarketSnapshot:
    """Fetch snapshot and enforce minimum OHLCV bars (shared by analyze, train, backtest)."""
    bars = min_bars if min_bars is not None else resolve_min_ohlcv_bars(settings)
    return await hub.get_snapshot(
        query,
        trace_id=trace_id,
        publish=publish,
        require_min_bars=bars,
    )
