"""Pure shaping helpers for the master-compatible Binance bridge contracts.

The React frontend ported from ``origin/master`` reads the response shapes of
master's ``BinanceService`` / ``BinanceMetadataRegistry`` (field names such as
``fundingRate8h``, ``tierLevel``, ``tickSize``). This module turns raw *public*
Binance USDⓈ-M payloads into those shapes. It performs no I/O except reading
``config/universe_tiers.yaml``; the HTTP calls live in ``frontend_bridge``.

Honesty rules (differences from master, on purpose):

* a value Binance did not return is ``None`` - never master's seeded fallback
  (``tickSize '0.01'``, ``fundingRate8h 0.0001``, ``markPrice = lastPrice`` ...);
* indicators (``ma20`` / ``ma50`` / ``rsi``) are computed only from the bars in
  the response and omitted where the window is not yet full;
* tier labels are catalogue/curation labels, never qualification or authority.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

UNIVERSE_TIERS_PATH = Path(__file__).resolve().parents[3] / "config" / "universe_tiers.yaml"
# Curated tiers and default lists come from the crypto 20 index (symbol standard, CHG-2026-11-013):
# tier 6 / default tickers / default funding = the core 10, tier 5 = the 20 members, as USDT-M
# perpetual symbols. Relative to the working directory (the server runs from the repo root).
INDEX_CONTRACT_PATH = Path("data") / "universe" / "binance_index20_v1.json"

# master BinanceMetadataRegistry thresholds (also the fallback when the YAML is absent).
DEFAULT_LIQUIDITY_MIN_QUOTE_VOLUME = 10_000_000.0
DEFAULT_MONITORED_MIN_QUOTE_VOLUME = 50_000_000.0

TIER_ORDER = (
    "ALL_ACTIVE",
    "TRADABLE",
    "DATA_COVERED",
    "LIQUIDITY_SCREENED",
    "STRATEGY_MONITORED",
    "QUALIFIED_TRADING",
)
TIER_LEVEL = {name: index + 1 for index, name in enumerate(TIER_ORDER)}

# Static official max-leverage table, verbatim from master
# src/server/services/BinanceService.ts BINANCE_OFFICIAL_MAX_LEVERAGE. Served
# without any signed /fapi/v1/leverageBracket call; it can lag Binance changes.
BINANCE_OFFICIAL_MAX_LEVERAGE: dict[str, int] = {
    "BTCUSDT": 125,
    "ETHUSDT": 100,
    "SOLUSDT": 100,
    "BNBUSDT": 75,
    "DOGEUSDT": 75,
    "XRPUSDT": 75,
    "ADAUSDT": 75,
    "AVAXUSDT": 75,
    "LINKUSDT": 75,
    "SUIUSDT": 50,
    "PEPEUSDT": 50,
    "DEFAULT": 50,
}

# Binance USDⓈ-M /fapi/v1/klines native intervals.
FAPI_KLINE_INTERVALS = (
    "1m", "3m", "5m", "15m", "30m",
    "1h", "2h", "4h", "6h", "8h", "12h",
    "1d", "3d", "1w", "1M",
)
# master-only intervals built from real 1M bars (calendar-aligned here).
AGGREGATED_MONTH_INTERVALS = {"6M": 6, "12M": 12}
INTERVAL_ALIASES = {"1month": "1M"}
DEFAULT_FUNDING_INTERVAL_HOURS = 8


def clean_symbol(symbol: str) -> str:
    """``BTC/USDT`` / ``BTC/USDT:USDT`` / ``btcusdt`` -> ``BTCUSDT``."""
    return str(symbol).split(":", 1)[0].replace("/", "").replace("-", "").strip().upper()


def split_symbols(param: str | None) -> list[str]:
    if not param:
        return []
    out: list[str] = []
    for part in str(param).split(","):
        sym = clean_symbol(part)
        if sym and sym not in out:
            out.append(sym)
    return out


def to_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def to_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return None


def ms_to_iso(ms: float | int | None) -> str | None:
    if ms is None:
        return None
    return datetime.fromtimestamp(float(ms) / 1000.0, tz=timezone.utc).isoformat()


# --- universe tiers --------------------------------------------------------


@dataclass(frozen=True)
class UniverseTierConfig:
    tier6_symbols: frozenset[str]
    tier5_symbols: frozenset[str]  # includes every tier-6 symbol (master semantics)
    liquidity_min_quote_volume: float
    monitored_min_quote_volume: float
    default_ticker_symbols: tuple[str, ...]
    default_funding_symbols: tuple[str, ...]
    source: str


def load_universe_tiers(
    path: Path | None = None,
    *,
    data_dir: Path | None = None,
    now: datetime | None = None,
) -> UniverseTierConfig:
    """Thresholds from ``config/universe_tiers.yaml``; curated sets from the crypto 20 index.

    Resolves ``<data_dir>/universe/binance_index20_v1.json`` first when ``data_dir`` is provided,
    falling back to ``INDEX_CONTRACT_PATH`` (``data/universe/binance_index20_v1.json``).
    A missing / invalid / stale index contract gives empty curated sets (fail-closed: no
    symbol is promoted to tier 5/6 and there is no default list), never a hand-written list.
    """
    target = Path(path) if path is not None else UNIVERSE_TIERS_PATH
    doc: Mapping[str, Any] = {}
    source = str(target)
    try:
        import yaml

        loaded = yaml.safe_load(target.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            doc = loaded
        else:
            source = f"unavailable:invalid:{target}"
    except FileNotFoundError:
        source = f"unavailable:missing:{target}"
    except Exception as exc:  # noqa: BLE001 - fail closed to empty curation
        source = f"unavailable:{type(exc).__name__}:{target}"
    thresholds = doc.get("thresholds") if isinstance(doc.get("thresholds"), dict) else {}
    liquidity = to_float(thresholds.get("liquidity_screened_min_quote_volume_usdt"))
    monitored = to_float(thresholds.get("strategy_monitored_min_quote_volume_usdt"))
    from sigforge.layer0_universe.crypto_index import CONTRACT_RELPATH, IndexContractError, load_index_contract, month_view

    core: tuple[str, ...] = ()
    members: tuple[str, ...] = ()
    contract_path = INDEX_CONTRACT_PATH
    if data_dir is not None:
        candidate = Path(data_dir) / CONTRACT_RELPATH
        if candidate.is_file():
            contract_path = candidate
    try:
        contract = load_index_contract(contract_path)
        view = month_view(contract, now or datetime.now(timezone.utc))
        core = tuple(contract.perp_symbol(s) for s in view.core)
        members = tuple(contract.perp_symbol(s) for s in view.members)
        source = f"index:binance_index20_v1:{view.month}; thresholds:{source}"
    except IndexContractError as exc:
        source = f"unavailable:index:{exc}; thresholds:{source}"
    tier6 = frozenset(core)
    tier5 = frozenset(members) | tier6
    return UniverseTierConfig(
        tier6_symbols=tier6,
        tier5_symbols=tier5,
        liquidity_min_quote_volume=liquidity if liquidity is not None else DEFAULT_LIQUIDITY_MIN_QUOTE_VOLUME,
        monitored_min_quote_volume=monitored if monitored is not None else DEFAULT_MONITORED_MIN_QUOTE_VOLUME,
        default_ticker_symbols=core,
        default_funding_symbols=core,
        source=source,
    )


def classify_tier(
    entry: Mapping[str, Any], quote_volume: float | None, cfg: UniverseTierConfig
) -> tuple[str, int, str]:
    """Master ``BinanceMetadataRegistry.syncFromBinance`` six-tier ladder."""
    symbol = str(entry.get("symbol") or "")
    is_trading = entry.get("status") == "TRADING"
    is_perp = entry.get("contractType") == "PERPETUAL"
    if not (is_trading and is_perp):
        return (
            "ALL_ACTIVE",
            1,
            f"Disqualified from execution: status={entry.get('status')}, contractType={entry.get('contractType')}",
        )
    tier, reason = "TRADABLE", "Tier 2: Standard USDT-Margined Perpetual contract in active TRADING status."
    if quote_volume is not None and quote_volume > 0:
        tier, reason = "DATA_COVERED", "Tier 3: Verified orderbook and active 24h market activity."
        if quote_volume >= cfg.liquidity_min_quote_volume:
            tier = "LIQUIDITY_SCREENED"
            reason = f"Tier 4: Liquidity screened with ${quote_volume / 1e6:.1f}M daily volume."
            if symbol in cfg.tier5_symbols or quote_volume >= cfg.monitored_min_quote_volume:
                tier = "STRATEGY_MONITORED"
                reason = "Tier 5: On the monitored watch-list (curated list or 24h volume threshold)."
            if symbol in cfg.tier6_symbols:
                tier = "QUALIFIED_TRADING"
                reason = (
                    "Tier 6: Curated watch-list symbol (config/universe_tiers.yaml) with screened "
                    "liquidity; a catalogue label, not certification or execution authority."
                )
    return tier, TIER_LEVEL[tier], reason


def _filter(entry: Mapping[str, Any], filter_type: str) -> Mapping[str, Any]:
    for item in entry.get("filters") or []:
        if isinstance(item, Mapping) and item.get("filterType") == filter_type:
            return item
    return {}


def contract_filter_spec(entry: Mapping[str, Any]) -> dict[str, Any]:
    """Master ``ContractFilterSpec`` from one raw exchangeInfo symbol (no defaults)."""
    price = _filter(entry, "PRICE_FILTER")
    lot = _filter(entry, "LOT_SIZE")
    notional = _filter(entry, "MIN_NOTIONAL")
    return {
        "symbol": entry.get("symbol"),
        "status": entry.get("status"),
        "pricePrecision": to_int(entry.get("pricePrecision")),
        "quantityPrecision": to_int(entry.get("quantityPrecision")),
        "tickSize": price.get("tickSize"),
        "minPrice": price.get("minPrice"),
        "maxPrice": price.get("maxPrice"),
        "stepSize": lot.get("stepSize"),
        "minQty": lot.get("minQty"),
        "maxQty": lot.get("maxQty"),
        "minNotional": notional.get("notional", notional.get("minNotional")),
    }


def enriched_symbol_meta(
    entry: Mapping[str, Any], ticker: Mapping[str, Any] | None, cfg: UniverseTierConfig
) -> dict[str, Any]:
    """Master ``EnrichedSymbolMeta`` (``ContractFilterSpec`` + tier fields)."""
    quote_volume = to_float(ticker.get("quoteVolume")) if ticker else None
    tier, level, reason = classify_tier(entry, quote_volume, cfg)
    symbol = str(entry.get("symbol") or "")
    meta = contract_filter_spec(entry)
    meta.update(
        {
            "baseAsset": entry.get("baseAsset") or symbol.replace("USDT", ""),
            "quoteAsset": entry.get("quoteAsset"),
            "marginAsset": entry.get("marginAsset"),
            "contractType": entry.get("contractType"),
            "onboardDate": entry.get("onboardDate"),
            "tier": tier,
            "tierLevel": level,
            "price24h": to_float(ticker.get("lastPrice")) if ticker else None,
            "volume24hUsdt": quote_volume,
            "priceChangePercent24h": to_float(ticker.get("priceChangePercent")) if ticker else None,
            # master declares the field but never fills it during sync.
            "fundingRate8h": None,
            "isDelistedOrSuspended": entry.get("status") != "TRADING",
            "qualificationReason": reason,
        }
    )
    return meta


def build_symbol_registry(
    exchange_info: Mapping[str, Any],
    tickers: Sequence[Mapping[str, Any]] | None,
    cfg: UniverseTierConfig,
) -> list[dict[str, Any]]:
    by_symbol = {
        str(t.get("symbol")): t for t in (tickers or []) if isinstance(t, Mapping) and t.get("symbol")
    }
    out: list[dict[str, Any]] = []
    for entry in exchange_info.get("symbols") or []:
        if not isinstance(entry, Mapping) or entry.get("quoteAsset") != "USDT":
            continue
        out.append(enriched_symbol_meta(entry, by_symbol.get(str(entry.get("symbol"))), cfg))
    return out


def query_symbols(
    registry: Iterable[Mapping[str, Any]],
    *,
    min_tier: str | None = None,
    search: str = "",
    sort_by: str | None = None,
) -> list[dict[str, Any]]:
    rows = [dict(r) for r in registry]
    if min_tier:
        required = TIER_LEVEL[min_tier]
        rows = [r for r in rows if int(r.get("tierLevel") or 0) >= required]
    q = search.strip().upper()
    if q:
        rows = [r for r in rows if q in str(r.get("symbol")) or q in str(r.get("baseAsset") or "")]
    if sort_by == "change":
        rows.sort(key=lambda r: abs(r.get("priceChangePercent24h") or 0.0), reverse=True)
    elif sort_by == "symbol":
        rows.sort(key=lambda r: str(r.get("symbol")))
    else:
        rows.sort(key=lambda r: (-(r.get("tierLevel") or 0), -(r.get("volume24hUsdt") or 0.0)))
    return rows


def pool_statistics(registry: Sequence[Mapping[str, Any]], last_updated_ms: float | None) -> dict[str, Any]:
    counts = {name: 0 for name in TIER_ORDER}
    for row in registry:
        tier = row.get("tier")
        if tier in counts:
            counts[tier] += 1
    return {
        "totalSymbols": len(registry),
        "tierCounts": counts,
        "lastUpdatedUtc": ms_to_iso(last_updated_ms),
    }


# --- tickers / funding -----------------------------------------------------


def ticker_item(
    symbol: str, ticker: Mapping[str, Any], premium: Mapping[str, Any] | None
) -> dict[str, Any]:
    """Master ``getLiveTickers`` row; premium-derived fields are null when absent."""
    return {
        "symbol": symbol,
        "lastPrice": to_float(ticker.get("lastPrice")),
        "high24h": to_float(ticker.get("highPrice")),
        "low24h": to_float(ticker.get("lowPrice")),
        "volume24h": to_float(ticker.get("volume")),
        "volume24hUsdt": to_float(ticker.get("quoteVolume")),
        "change24hPct": to_float(ticker.get("priceChangePercent")),
        "markPrice": to_float(premium.get("markPrice")) if premium else None,
        "indexPrice": to_float(premium.get("indexPrice")) if premium else None,
        "fundingRate8h": to_float(premium.get("lastFundingRate")) if premium else None,
        "nextFundingTime": to_int(premium.get("nextFundingTime")) if premium else None,
        "closeTime": to_int(ticker.get("closeTime")),
    }


def funding_item(
    row: Mapping[str, Any], *, now_ms: int, interval_hours: int | None
) -> dict[str, Any]:
    """Master ``BinanceFundingRateItem`` + the interval used to annualize.

    ``fundingRate8h`` keeps master's name but is Binance's ``lastFundingRate``
    for the symbol's actual settlement interval; annualization uses that
    interval (``/fapi/v1/fundingInfo``), defaulting to 8h when not listed.
    """
    rate = to_float(row.get("lastFundingRate"))
    hours = interval_hours or DEFAULT_FUNDING_INTERVAL_HOURS
    next_time = to_int(row.get("nextFundingTime"))
    if next_time is not None and next_time <= 0:
        next_time = None
    return {
        "symbol": row.get("symbol"),
        "markPrice": to_float(row.get("markPrice")),
        "indexPrice": to_float(row.get("indexPrice")),
        "fundingRate8h": rate,
        "fundingRateAnnualizedPct": (
            round(rate * (24.0 / hours) * 365.0 * 100.0, 4) if rate is not None else None
        ),
        "nextFundingTime": next_time,
        "countdownMs": max(0, next_time - now_ms) if next_time is not None else None,
        "interestRate": to_float(row.get("interestRate")),
        "fundingIntervalHours": hours,
        "fundingIntervalSource": "fundingInfo" if interval_hours else "default-8h",
    }


def legacy_funding_rate(row: Mapping[str, Any]) -> dict[str, Any]:
    """The bridge's pre-master ``rates`` row (kept for additive compatibility)."""
    return {
        "symbol": row.get("symbol"),
        "markPrice": to_float(row.get("markPrice")),
        "indexPrice": to_float(row.get("indexPrice")),
        "fundingRate": to_float(row.get("lastFundingRate")),
        "nextFundingTime": row.get("nextFundingTime"),
    }


# --- klines ----------------------------------------------------------------


def normalize_interval(interval: str) -> str:
    return INTERVAL_ALIASES.get(interval, interval)


def kline_rows(raw: Sequence[Sequence[Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for bar in raw:
        open_time = int(bar[0])
        rows.append(
            {
                "time": open_time,
                "timestamp": open_time,
                "open": float(bar[1]),
                "high": float(bar[2]),
                "low": float(bar[3]),
                "close": float(bar[4]),
                "volume": float(bar[5]),
            }
        )
    return rows


def aggregate_months(rows: Sequence[Mapping[str, Any]], months: int) -> list[dict[str, Any]]:
    """Aggregate real 1M bars into calendar-aligned ``months``-month bars.

    Buckets start at Jan (12M) or Jan/Jul (6M). ``partial`` marks a bucket with
    fewer monthly bars than its span (listing start or the current period).
    """
    buckets: dict[tuple[int, int], list[Mapping[str, Any]]] = {}
    for row in rows:
        dt = datetime.fromtimestamp(row["timestamp"] / 1000.0, tz=timezone.utc)
        key = (dt.year, (dt.month - 1) // months)
        buckets.setdefault(key, []).append(row)
    out: list[dict[str, Any]] = []
    for key in sorted(buckets):
        chunk = sorted(buckets[key], key=lambda r: r["timestamp"])
        ts = chunk[0]["timestamp"]
        out.append(
            {
                "time": ts,
                "timestamp": ts,
                "open": chunk[0]["open"],
                "high": max(c["high"] for c in chunk),
                "low": min(c["low"] for c in chunk),
                "close": chunk[-1]["close"],
                "volume": sum(c["volume"] for c in chunk),
                "partial": len(chunk) < months,
            }
        )
    return out


def add_indicators(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Attach SMA20 / SMA50 / Wilder RSI(14) computed from these bars only.

    A field is omitted (not null, matching master's optional fields) until its
    window is full. RSI: first average = SMA of the first 14 changes, then
    Wilder smoothing; avg loss 0 -> 100, flat window -> omitted.
    """
    closes = [float(r["close"]) for r in rows]
    for i in range(len(rows)):
        if i >= 19:
            rows[i]["ma20"] = sum(closes[i - 19 : i + 1]) / 20.0
        if i >= 49:
            rows[i]["ma50"] = sum(closes[i - 49 : i + 1]) / 50.0
    period = 14
    if len(closes) > period:
        gains = [max(closes[i] - closes[i - 1], 0.0) for i in range(1, len(closes))]
        losses = [max(closes[i - 1] - closes[i], 0.0) for i in range(1, len(closes))]
        avg_gain = sum(gains[:period]) / period
        avg_loss = sum(losses[:period]) / period
        for i in range(period, len(closes)):
            if i > period:
                avg_gain = (avg_gain * (period - 1) + gains[i - 1]) / period
                avg_loss = (avg_loss * (period - 1) + losses[i - 1]) / period
            if avg_loss == 0.0 and avg_gain == 0.0:
                continue
            rsi = 100.0 if avg_loss == 0.0 else 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)
            rows[i]["rsi"] = round(rsi, 2)
    return rows


# --- leverage --------------------------------------------------------------


def max_leverage(symbol: str) -> tuple[int, bool]:
    """(max leverage, listed) from the static official table; DEFAULT otherwise."""
    clean = clean_symbol(symbol)
    if clean in BINANCE_OFFICIAL_MAX_LEVERAGE and clean != "DEFAULT":
        return BINANCE_OFFICIAL_MAX_LEVERAGE[clean], True
    return BINANCE_OFFICIAL_MAX_LEVERAGE["DEFAULT"], False
