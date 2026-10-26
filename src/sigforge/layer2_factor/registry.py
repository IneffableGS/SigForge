from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer1_data.close_features import momentum as _momentum
from sigforge.layer1_data.close_features import rsi as _rsi
from sigforge.layer1_data.close_features import volatility as _volatility
from sigforge.layer2_factor.orderbook import ORDERBOOK_FACTOR_IDS
from sigforge.layer2_factor.orderbook_timeseries import ORDERBOOK_TIMESERIES_FACTOR_IDS
from sigforge.layer2_factor.trades import TRADES_FACTOR_IDS

FACTOR_SETS: dict[str, list[str]] = {
    "technical": [
        "return_1d",
        "return_7d",
        "return_30d",
        "volatility_20d",
        "rsi_14",
        "ma_dev_20",
        "volume_ratio",
        "volume_rank_cs",
        "volume_ping_1h",
        "net_vol_1h_pct",
    ],
    "derivatives": [
        "funding_rate",
        "funding_zscore",
        "oi_change_24h",
        "long_short_ratio",
        "liq_bias",
    ],
    "onchain": [
        "exchange_netflow_proxy",
        "active_addresses_proxy",
    ],
    "news": [
        "macro_news_sentiment",
        "symbol_news_count_24h",
        "symbol_news_sentiment",
    ],
    "graph": [
        "btc_corr_7d",
        "btc_lead_lag",
        "graph_neighbor_mom",
        "defi_systemic_score",
    ],
    "orderbook": ORDERBOOK_FACTOR_IDS
    + ORDERBOOK_TIMESERIES_FACTOR_IDS
    + TRADES_FACTOR_IDS,
}

ALL_FACTOR_IDS: list[str] = sorted({fid for ids in FACTOR_SETS.values() for fid in ids})


def factor_ids_for_sets(factor_sets: list[str]) -> list[str]:
    ids: list[str] = []
    seen: set[str] = set()
    for name in factor_sets:
        for fid in FACTOR_SETS.get(name, []):
            if fid not in seen:
                seen.add(fid)
                ids.append(fid)
    return ids


def bars_for_days(timeframe: str, days: float) -> int:
    per_day = {
        "1m": 1440,
        "5m": 288,
        "15m": 96,
        "1h": 24,
        "4h": 6,
        "1d": 1,
    }.get(timeframe, 24)
    return max(2, int(per_day * days))


def compute_technical(bars: list[OHLCVBar], *, timeframe: str) -> dict[str, float]:
    if not bars:
        return {}
    closes = [b.close for b in bars]
    volumes = [b.volume for b in bars]
    last = closes[-1]

    ma_window = min(20, len(closes))
    ma = sum(closes[-ma_window:]) / ma_window if ma_window else last
    ma_dev = (last - ma) / ma if ma else 0.0

    vol_window = min(20, len(volumes))
    avg_vol = sum(volumes[-vol_window:]) / vol_window if vol_window else 0.0
    volume_ratio = (volumes[-1] / avg_vol) if avg_vol else 1.0

    vol_bars = bars_for_days(timeframe, 20)
    return {
        "return_1d": _momentum(closes, bars_for_days(timeframe, 1)),
        "return_7d": _momentum(closes, bars_for_days(timeframe, 7)),
        "return_30d": _momentum(closes, bars_for_days(timeframe, 30)),
        "volatility_20d": _volatility(closes, min(vol_bars, len(closes))),
        "rsi_14": _rsi(closes, 14),
        "ma_dev_20": ma_dev,
        "volume_ratio": volume_ratio,
    }


def compute_derivatives(snapshot: MarketSnapshot) -> dict[str, float]:
    out: dict[str, float] = {}
    if snapshot.funding_rate is not None:
        out["funding_rate"] = float(snapshot.funding_rate)
        meta = snapshot.metadata or {}
        z = meta.get("funding_zscore")
        out["funding_zscore"] = float(z) if z is not None else float(snapshot.funding_rate) / 0.001

    if snapshot.open_interest is not None:
        meta = snapshot.metadata or {}
        oi_chg = meta.get("oi_change_24h")
        if oi_chg is not None:
            out["oi_change_24h"] = float(oi_chg)

    deriv = snapshot.derivatives or {}
    ls = deriv.get("long_short_ratio")
    if ls is not None:
        out["long_short_ratio"] = float(ls) - 1.0

    heatmap = deriv.get("liquidation_heatmap_bias")
    if heatmap == "short_squeeze_risk":
        out["liq_bias"] = 0.5
    elif heatmap == "long_cascade_risk":
        out["liq_bias"] = -0.5
    elif heatmap is not None:
        out["liq_bias"] = 0.0

    return out


def symbol_base(symbol: str) -> str:
    return symbol.split(":")[0].split("/")[0].upper()


def compute_onchain(
    snapshot: MarketSnapshot,
    *,
    daily_cache: dict[str, dict[str, float]] | None = None,
) -> dict[str, float]:
    out: dict[str, float] = {}
    oc = snapshot.onchain or {}
    netflow = oc.get("exchange_netflow_proxy")
    if netflow is not None:
        out["exchange_netflow_proxy"] = max(min(float(netflow), 1.0), -1.0)
    active = oc.get("active_addresses_proxy") or oc.get("active_addresses")
    if active is not None:
        out["active_addresses_proxy"] = float(active)

    if daily_cache:
        cached = daily_cache.get(snapshot.symbol, {})
        if "exchange_netflow_proxy" not in out and "exchange_netflow_proxy" in cached:
            out["exchange_netflow_proxy"] = float(cached["exchange_netflow_proxy"])
        if "active_addresses_proxy" not in out and "active_addresses_proxy" in cached:
            out["active_addresses_proxy"] = float(cached["active_addresses_proxy"])
    return out


def compute_macro_news_sentiment(snapshot: MarketSnapshot) -> float:
    from sigforge.intelligence.news_features import extract_news_event_features

    return extract_news_event_features(snapshot).news_signal


def compute_news(
    symbol: str,
    snapshot: MarketSnapshot,
    *,
    macro_sentiment: float,
) -> dict[str, float]:
    from sigforge.intelligence.news_features import extract_news_event_features

    base = symbol_base(symbol)
    count = sum(1 for item in snapshot.news if base in item.title.upper())
    feats = extract_news_event_features(snapshot)
    return {
        "macro_news_sentiment": macro_sentiment,
        "symbol_news_count_24h": float(min(count, 24)),
        "symbol_news_sentiment": feats.news_signal,
    }


def horizon_to_bars(timeframe: str, horizon: str) -> int:
    if horizon.endswith("h"):
        hours = float(horizon[:-1])
        return max(1, int(bars_for_days(timeframe, hours / 24.0)))
    if horizon.endswith("d"):
        days = float(horizon[:-1])
        return bars_for_days(timeframe, days)
    return bars_for_days(timeframe, 1)


def realized_forward_returns(
    bars: list[OHLCVBar],
    *,
    timeframe: str,
    as_of: datetime,
    horizons: list[str] | None = None,
) -> dict[str, tuple[datetime, float]]:
    """Forward returns that have just been realized at ``as_of``.

    For each horizon h the value is close(bar closing at as_of) / close(bar
    closing at as_of - h) - 1, keyed to the start bucket ``as_of - h``: it is the
    (as_of - h, as_of] return that factors stored at ``as_of - h`` try to predict.
    Only fully closed bars are used (a bar closes at open + timeframe); when either
    end bar is missing the horizon is left out instead of approximated.
    """
    from sigforge.layer2_factor.ic_profile import horizon_hours

    horizons = horizons or ["4h", "1d"]
    bar_ms = int(horizon_hours(timeframe) * 3_600_000)
    end_ms = int(as_of.astimezone(timezone.utc).timestamp() * 1000)
    close_at = {b.timestamp + bar_ms: b.close for b in bars if b.timestamp + bar_ms <= end_ms}
    end = close_at.get(end_ms)
    if not end:
        return {}
    out: dict[str, tuple[datetime, float]] = {}
    for horizon in horizons:
        span = timedelta(hours=horizon_hours(horizon))
        start = close_at.get(end_ms - int(span.total_seconds() * 1000))
        if start:
            out[horizon] = (as_of - span, end / start - 1.0)
    return out


def compute_forward_returns(
    bars: list[OHLCVBar],
    *,
    timeframe: str,
    horizons: list[str] | None = None,
) -> dict[str, float]:
    """Return realized over the last h ending at the last bar (backward-looking).

    Not a forward return: storing it as forward_returns(ts) correlates factors with
    the past (CHG-2026-10-005). The factor engine uses ``realized_forward_returns``.
    """
    horizons = horizons or ["4h", "1d"]
    if len(bars) < 3:
        return {}
    closes = [b.close for b in bars]
    last = closes[-1]
    if not last:
        return {}

    out: dict[str, float] = {}
    for horizon in horizons:
        steps = horizon_to_bars(timeframe, horizon)
        if len(closes) <= steps:
            continue
        base = closes[-1 - steps]
        if base:
            out[horizon] = (last - base) / base
    return out


def apply_volume_rank_cs(panel: dict[str, dict[str, float]], volumes: dict[str, float]) -> None:
    if not volumes:
        return
    symbols = [s for s in panel if s in volumes]
    if not symbols:
        return
    if len(symbols) == 1:
        panel[symbols[0]]["volume_rank_cs"] = 0.5
        return
    ranked = sorted(symbols, key=lambda s: volumes.get(s, 0.0))
    n = len(ranked)
    for i, sym in enumerate(ranked):
        panel[sym]["volume_rank_cs"] = i / (n - 1)


def zscore_cross_section(values: dict[str, float]) -> dict[str, float]:
    if len(values) < 2:
        return {k: 0.0 for k in values}
    xs = list(values.values())
    mean = sum(xs) / len(xs)
    var = sum((x - mean) ** 2 for x in xs) / len(xs)
    std = math.sqrt(var) if var > 0 else 0.0
    if std == 0:
        return {k: 0.0 for k in values}
    return {k: (v - mean) / std for k, v in values.items()}
