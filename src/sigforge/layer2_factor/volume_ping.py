from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from sigforge.core.config.settings import VolumePingSettings
from sigforge.layer1_data.models import OHLCVBar

AlertLevel = Literal["none", "yellow", "red"]


@dataclass(frozen=True)
class VolumePingMetrics:
    ping_count: int
    net_vol_1h_pct: float
    net_vol_btc_1h: float
    last_bar_vol_pct: float
    alert_level: AlertLevel


def net_base_volume(bar: OHLCVBar) -> float:
    """Taker-buy minus taker-sell in base asset (Binance kline field #9)."""
    if bar.taker_buy_volume is None:
        return 0.0
    return 2.0 * bar.taker_buy_volume - bar.volume


def is_positive_ping(
    bar: OHLCVBar,
    *,
    vol_24h_quote: float,
    btc_price: float,
    vol_pct_threshold: float = 0.3,
    net_btc_threshold: float = 10.0,
) -> bool:
    """Heroku rule: net buy burst > vol_pct_threshold % of 24h vol OR > net_btc_threshold BTC."""
    net_base = net_base_volume(bar)
    if net_base <= 0:
        return False
    net_quote = net_base * bar.close
    net_btc = net_quote / btc_price if btc_price > 0 else 0.0
    bar_quote = bar.quote_volume or (bar.volume * bar.close)
    bar_vol_pct = (bar_quote / vol_24h_quote * 100.0) if vol_24h_quote > 0 else 0.0
    return bar_vol_pct > vol_pct_threshold or net_btc >= net_btc_threshold


def alert_level_for_pings(ping_count: int, settings: VolumePingSettings) -> AlertLevel:
    if ping_count >= settings.min_pings_red:
        return "red"
    if ping_count >= settings.min_pings_yellow:
        return "yellow"
    return "none"


def compute_volume_ping(
    bars_1m: list[OHLCVBar],
    *,
    vol_24h_quote: float,
    btc_price: float,
    settings: VolumePingSettings | None = None,
) -> VolumePingMetrics:
    """Aggregate 1m bars into hourly ping metrics (rolling window, last N closed bars)."""
    cfg = settings or VolumePingSettings()
    window = bars_1m[-cfg.bars_1m :] if bars_1m else []
    if not window or btc_price <= 0:
        return VolumePingMetrics(
            ping_count=0,
            net_vol_1h_pct=0.0,
            net_vol_btc_1h=0.0,
            last_bar_vol_pct=0.0,
            alert_level="none",
        )

    ping_count = 0
    net_quote_sum = 0.0
    last_bar_vol_pct = 0.0
    for bar in window:
        net_base = net_base_volume(bar)
        net_quote_sum += net_base * bar.close
        if is_positive_ping(
            bar,
            vol_24h_quote=vol_24h_quote,
            btc_price=btc_price,
            vol_pct_threshold=cfg.ping_vol_pct_threshold,
            net_btc_threshold=cfg.ping_net_btc_threshold,
        ):
            ping_count += 1

    last = window[-1]
    last_quote = last.quote_volume or (last.volume * last.close)
    last_bar_vol_pct = (last_quote / vol_24h_quote * 100.0) if vol_24h_quote > 0 else 0.0
    net_vol_1h_pct = (net_quote_sum / vol_24h_quote * 100.0) if vol_24h_quote > 0 else 0.0
    net_vol_btc_1h = net_quote_sum / btc_price if btc_price > 0 else 0.0

    return VolumePingMetrics(
        ping_count=ping_count,
        net_vol_1h_pct=net_vol_1h_pct,
        net_vol_btc_1h=net_vol_btc_1h,
        last_bar_vol_pct=last_bar_vol_pct,
        alert_level=alert_level_for_pings(ping_count, cfg),
    )


def volume_ping_factors(metrics: VolumePingMetrics) -> dict[str, float]:
    return {
        "volume_ping_1h": float(metrics.ping_count),
        "net_vol_1h_pct": metrics.net_vol_1h_pct,
    }
