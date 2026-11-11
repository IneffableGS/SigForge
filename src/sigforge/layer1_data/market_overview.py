"""Market overview projections for the "市场数据总览" page (display only, read-only).

Pure functions over public venue payloads (Binance, Deribit, Bybit, OKX, Coinalyze, alternative.me); the API bridge
(``api/bridge_market.py``) fetches and caches. Nothing here persists, scores or feeds a decision.

Coverage is what the free public APIs give, and every block names it:

* options open interest -- Deribit book summaries (BTC / ETH options; the largest crypto options
  venue, not all of them); notional at the Deribit index price;
* futures open interest -- Binance USDT-M (``openInterestHist`` value) and COIN-M perpetual, Bybit
  USDT perpetual, OKX USDT swap, Deribit inverse futures; venues not listed (CME, Bitget, Gate ...)
  are absent, so an options/futures ratio over these venues reads high against an all-venue one;
* liquidations -- Coinalyze ``liquidation-history`` (hourly, ``convert_to_usd``) of the Crypto 20
  index members' USDT perpetuals on Binance and Bybit. Coinalyze meters its free API by symbols
  (about 40 a minute per key, shared with the analysis stack), so OKX, coin-margined contracts,
  other venues and other coins are absent: it is not a market-wide total. (The market-stream
  collector that fed this block was retired on 2026-11-10.)
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Iterable, Mapping

_MONTHS = {m: i for i, m in enumerate(
    ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"), start=1)}
DERIBIT_EXPIRY_HOUR_UTC = 8  # Deribit options and futures expire at 08:00 UTC
_HOUR_MS = 3_600_000
_DAY_MS = 24 * _HOUR_MS

# COIN-M perpetual contract size in USD (Binance dapi).
BINANCE_COINM_CONTRACT_USD = {"BTC": 100.0, "ETH": 10.0}


def _num(value: Any) -> float | None:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if out == out and out not in (float("inf"), float("-inf")) else None


# --- options (Deribit) --------------------------------------------------------------------


def parse_option_instrument(name: str) -> tuple[str, date, float, str] | None:
    """``BTC-25DEC26-104000-C`` -> (currency, expiry date, strike, "C" | "P"); None if not an option name."""
    parts = str(name).split("-")
    if len(parts) != 4 or parts[3] not in ("C", "P"):
        return None
    currency, exp, strike_raw, kind = parts
    try:
        day = int(exp[:-5])
        month = _MONTHS[exp[-5:-2]]
        year = 2000 + int(exp[-2:])
        expiry = date(year, month, day)
        strike = float(strike_raw.replace("d", "."))  # Deribit writes decimal strikes as "0d5"
    except (KeyError, ValueError):
        return None
    return currency, expiry, strike, kind


def max_pain(strikes: Mapping[float, tuple[float, float]]) -> float | None:
    """The settlement strike that minimizes the intrinsic value paid to holders of the open interest.

    ``strikes``: strike -> (call OI, put OI). Candidates are the listed strikes; None without OI.
    """
    if not strikes or not any(c or p for c, p in strikes.values()):
        return None
    best: tuple[float, float] | None = None
    for settle in sorted(strikes):
        pain = sum(c * max(0.0, settle - k) + p * max(0.0, k - settle) for k, (c, p) in strikes.items())
        if best is None or pain < best[1]:
            best = (settle, pain)
    return best[0] if best else None


def _expiry_ms(expiry: date) -> int:
    return int(datetime(expiry.year, expiry.month, expiry.day, DERIBIT_EXPIRY_HOUR_UTC, tzinfo=timezone.utc)
               .timestamp() * 1000)


def summarize_options(rows: Iterable[Mapping[str, Any]], *, currency: str, now_ms: int) -> dict[str, Any]:
    """Deribit ``get_book_summary_by_currency(kind=option)`` rows -> OI by expiry and strike.

    OI is in coin (1 contract = 1 BTC / ETH); USD notional uses each row's index
    (``estimated_delivery_price``). Expired or unparsable rows are skipped, never guessed.
    """
    by_expiry: dict[date, dict[str, Any]] = {}
    index_prices: list[float] = []
    vol_call = vol_put = 0.0
    for row in rows:
        parsed = parse_option_instrument(str(row.get("instrument_name", "")))
        if parsed is None or parsed[0] != currency:
            continue
        _, expiry, strike, kind = parsed
        if _expiry_ms(expiry) <= now_ms:
            continue
        oi = _num(row.get("open_interest")) or 0.0
        index = _num(row.get("estimated_delivery_price"))
        if index:
            index_prices.append(index)
        volume = _num(row.get("volume")) or 0.0
        if kind == "C":
            vol_call += volume
        else:
            vol_put += volume
        slot = by_expiry.setdefault(expiry, {"strikes": {}, "call_usd": 0.0, "put_usd": 0.0})
        call_oi, put_oi = slot["strikes"].get(strike, (0.0, 0.0))
        slot["strikes"][strike] = (call_oi + oi, put_oi) if kind == "C" else (call_oi, put_oi + oi)
        if index:
            slot["call_usd" if kind == "C" else "put_usd"] += oi * index

    index_price = sorted(index_prices)[len(index_prices) // 2] if index_prices else None
    expiries = []
    total_call = total_put = total_usd = 0.0
    for expiry in sorted(by_expiry):
        slot = by_expiry[expiry]
        strikes = slot["strikes"]
        call_oi = sum(c for c, _ in strikes.values())
        put_oi = sum(p for _, p in strikes.values())
        usd = slot["call_usd"] + slot["put_usd"]
        total_call += call_oi
        total_put += put_oi
        total_usd += usd
        expires_at = _expiry_ms(expiry)
        expiries.append({
            "expiry": expiry.isoformat(),
            "expires_at_ms": expires_at,
            "days_to_expiry": round((expires_at - now_ms) / _DAY_MS, 2),
            "call_oi": round(call_oi, 4),
            "put_oi": round(put_oi, 4),
            "oi_usd": round(usd, 2),
            "put_call_ratio": round(put_oi / call_oi, 4) if call_oi > 0 else None,
            "max_pain": max_pain(strikes),
            "strikes": [
                {"strike": k, "call_oi": round(c, 4), "put_oi": round(p, 4)}
                for k, (c, p) in sorted(strikes.items())
                if c > 0 or p > 0
            ],
        })
    return {
        "currency": currency,
        "index_price": index_price,
        "call_oi": round(total_call, 4),
        "put_oi": round(total_put, 4),
        "oi_usd": round(total_usd, 2),
        "put_call_oi_ratio": round(total_put / total_call, 4) if total_call > 0 else None,
        "call_volume_24h": round(vol_call, 4),
        "put_volume_24h": round(vol_put, 4),
        "put_call_volume_ratio": round(vol_put / vol_call, 4) if vol_call > 0 else None,
        "expiries": expiries,
    }


# --- futures open interest -----------------------------------------------------------------


def binance_um_oi_usd(rows: Any) -> float | None:
    """``/futures/data/openInterestHist`` rows -> the latest ``sumOpenInterestValue`` (USD)."""
    if not isinstance(rows, list) or not rows or not isinstance(rows[-1], Mapping):
        return None
    return _num(rows[-1].get("sumOpenInterestValue"))


def binance_cm_oi_usd(payload: Any, *, currency: str) -> float | None:
    """``/dapi/v1/openInterest`` (contracts) x the COIN-M contract size in USD."""
    size = BINANCE_COINM_CONTRACT_USD.get(currency)
    contracts = _num(payload.get("openInterest")) if isinstance(payload, Mapping) else None
    return contracts * size if contracts is not None and size else None


def bybit_oi_usd(payload: Any) -> float | None:
    """``/v5/market/tickers`` -> ``openInterestValue`` (USD) of the one requested symbol."""
    try:
        return _num(payload["result"]["list"][0]["openInterestValue"])
    except (KeyError, IndexError, TypeError):
        return None


def okx_oi_usd(payload: Any) -> float | None:
    """``/api/v5/public/open-interest`` -> summed ``oiUsd`` of the returned swaps."""
    try:
        values = [_num(r.get("oiUsd")) for r in payload["data"]]
    except (KeyError, TypeError, AttributeError):
        return None
    values = [v for v in values if v is not None]
    return sum(values) if values else None


def deribit_futures_oi_usd(rows: Any) -> float | None:
    """Deribit inverse futures book summaries: ``open_interest`` is already in USD (contract = 10 USD)."""
    if not isinstance(rows, list):
        return None
    values = [_num(r.get("open_interest")) for r in rows
              if isinstance(r, Mapping) and r.get("quote_currency") == "USD"]
    values = [v for v in values if v is not None]
    return sum(values) if values else None


def options_futures_ratio(options_usd: float | None, venues: list[dict[str, Any]]) -> dict[str, Any]:
    """Options OI over the summed futures OI of the venues that answered; the rest are listed as missing."""
    answered = [v for v in venues if v.get("oi_usd") is not None]
    futures = sum(float(v["oi_usd"]) for v in answered) if answered else None
    return {
        "options_oi_usd": options_usd,
        "futures_oi_usd": futures,
        "ratio": round(options_usd / futures, 4) if options_usd is not None and futures else None,
        "venues": venues,
        "missing_venues": [v["venue"] for v in venues if v.get("oi_usd") is None],
    }


# --- heatmap & long/short & fear-greed ------------------------------------------------------


def heatmap_tiles(tickers: Any, *, limit: int, now_ms: int) -> list[dict[str, Any]]:
    """Binance ``/fapi/v1/ticker/24hr`` -> the ``limit`` most-traded live USDT perpetuals.

    Dated contracts (``_``) and symbols whose 24h window closed over an hour ago (delisted / settling)
    are dropped. Tile size is the 24h quote volume, colour the 24h change: the page says so.
    """
    rows = []
    for t in tickers if isinstance(tickers, list) else []:
        if not isinstance(t, Mapping):
            continue
        symbol = str(t.get("symbol", ""))
        close_ms = _num(t.get("closeTime"))
        volume = _num(t.get("quoteVolume"))
        if not symbol.endswith("USDT") or "_" in symbol or not volume or volume <= 0:
            continue
        if close_ms is None or now_ms - close_ms > _HOUR_MS:
            continue
        rows.append({
            "symbol": symbol,
            "base": symbol[: -len("USDT")],
            "last_price": _num(t.get("lastPrice")),
            "change_pct": _num(t.get("priceChangePercent")),
            "quote_volume": volume,
        })
    rows.sort(key=lambda r: r["quote_volume"], reverse=True)
    return rows[: max(0, int(limit))]


def ratio_series(rows: Any, *, field: str) -> list[dict[str, Any]]:
    """Binance ``/futures/data/*Ratio`` rows -> ``[{t, value, long_share}]`` oldest first."""
    out = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, Mapping):
            continue
        t = _num(row.get("timestamp"))
        value = _num(row.get(field))
        if t is None or value is None:
            continue
        out.append({"t": int(t), "value": value, "long_share": _num(row.get("longAccount"))})
    out.sort(key=lambda r: r["t"])
    return out


def fear_greed_series(payload: Any) -> list[dict[str, Any]]:
    """alternative.me ``/fng/`` -> ``[{t, value, classification}]`` oldest first."""
    out = []
    data = payload.get("data") if isinstance(payload, Mapping) else None
    for row in data if isinstance(data, list) else []:
        if not isinstance(row, Mapping):
            continue
        ts = _num(row.get("timestamp"))
        value = _num(row.get("value"))
        if ts is None or value is None:
            continue
        out.append({"t": int(ts) * 1000, "value": int(value),
                    "classification": str(row.get("value_classification") or "") or None})
    out.sort(key=lambda r: r["t"])
    return out


# --- liquidations (Coinalyze) --------------------------------------------------------------

# Coinalyze exchange codes (``/exchanges``) for the venues the block covers. Hyperliquid answered no
# liquidations through Coinalyze (2026-11-10); OKX and coin-margined markets do not fit the symbol budget.
COINALYZE_VENUES = {"A": "binance", "6": "bybit"}
COINALYZE_BATCH = 20  # Coinalyze takes at most 20 symbols per request
_SCALE_PREFIXES = ("1000000", "100000", "10000", "1000", "1M")


def normalize_base(asset: str) -> str:
    """``1000PEPE`` / ``kPEPE`` -> ``PEPE``: venues quote small coins in multiples."""
    a = str(asset).upper()
    for prefix in _SCALE_PREFIXES:
        if a.startswith(prefix) and len(a) > len(prefix):
            return a[len(prefix):]
    return a[1:] if a.startswith("K") and len(a) > 3 and a[1:] in ("PEPE", "SHIB", "BONK", "FLOKI") else a


def coinalyze_liquidation_markets(markets: Any, bases: Iterable[str]) -> dict[str, dict[str, str]]:
    """``/future-markets`` -> the USDT perpetual (stable-margined) of each of ``bases`` on each covered venue.

    Returns ``{coinalyze symbol: {"base": ..., "venue": ..., "margined": ...}}``; one market per (coin, venue).
    """
    wanted = {normalize_base(b) for b in bases}
    out: dict[str, dict[str, str]] = {}
    taken: set[tuple[str, str]] = set()
    rows = sorted((m for m in (markets if isinstance(markets, list) else []) if isinstance(m, Mapping)),
                  key=lambda m: str(m.get("symbol")))
    for m in rows:
        if not m.get("is_perpetual") or m.get("quote_asset") != "USDT" or m.get("margined") != "STABLE":
            continue
        venue = COINALYZE_VENUES.get(str(m.get("exchange")))
        base = normalize_base(str(m.get("base_asset") or ""))
        symbol = m.get("symbol")
        if venue and base in wanted and isinstance(symbol, str) and (base, venue) not in taken:
            taken.add((base, venue))
            out[symbol] = {"base": base, "venue": venue, "margined": str(m.get("margined") or "")}
    return out


def summarize_coinalyze_liquidations(
    blocks: Any,
    markets: Mapping[str, Mapping[str, str]],
    *,
    hours: int,
    now_ms: int,
    top: int = 12,
) -> dict[str, Any]:
    """Coinalyze ``liquidation-history`` blocks -> long / short liquidated USD over the last ``hours``.

    ``l`` is long liquidations, ``s`` short ones, both already in USD (``convert_to_usd``). Per venue:
    totals and the markets that reported; combined: hourly buckets and the coins with the most.
    An hour in which no covered market reported anything is listed in ``gap_hours`` (missing, not zero).
    """
    since = now_ms - hours * _HOUR_MS
    first_bucket = since - since % _HOUR_MS
    buckets: dict[int, dict[str, float]] = {}
    coins: dict[str, dict[str, float]] = {}
    venues = {v: {"long": 0.0, "short": 0.0, "markets": set()} for v in COINALYZE_VENUES.values()}
    for block in blocks if isinstance(blocks, list) else []:
        if not isinstance(block, Mapping):
            continue
        meta = markets.get(str(block.get("symbol")))
        if meta is None:
            continue
        for point in block.get("history") or []:
            t = _num(point.get("t")) if isinstance(point, Mapping) else None
            if t is None:
                continue
            t_ms = int(t) * 1000
            if t_ms < first_bucket or t_ms > now_ms:
                continue
            long_usd = _num(point.get("l")) or 0.0
            short_usd = _num(point.get("s")) or 0.0
            bucket = buckets.setdefault(t_ms - t_ms % _HOUR_MS, {"long": 0.0, "short": 0.0, "points": 0})
            bucket["long"] += long_usd
            bucket["short"] += short_usd
            bucket["points"] += 1
            venue = venues[meta["venue"]]
            venue["long"] += long_usd
            venue["short"] += short_usd
            venue["markets"].add(str(block.get("symbol")))
            coin = coins.setdefault(meta["base"], {"long": 0.0, "short": 0.0})
            coin["long"] += long_usd
            coin["short"] += short_usd
    hourly = [
        {"t": t, "long_usd": round(buckets.get(t, {}).get("long", 0.0), 2),
         "short_usd": round(buckets.get(t, {}).get("short", 0.0), 2),
         "events": int(buckets.get(t, {}).get("points", 0))}
        for t in range(first_bucket, now_ms + 1, _HOUR_MS)
    ]
    reported = any(h["events"] for h in hourly)
    covered = {v: sum(1 for m in markets.values() if m["venue"] == v) for v in COINALYZE_VENUES.values()}
    venue_rows = [
        {"venue": v, "available": bool(data["markets"]), "long_usd": round(data["long"], 2),
         "short_usd": round(data["short"], 2), "events": len(data["markets"]), "markets_covered": covered[v],
         "coverage": f"Coinalyze: {covered[v]} USDT perpetuals of the Crypto 20 members"}
        for v, data in venues.items()
    ]
    ranked = sorted(coins.items(), key=lambda kv: kv[1]["long"] + kv[1]["short"], reverse=True)[:top]
    return {
        "hours": hours,
        "since_ms": since,
        "long_usd": round(sum(v["long_usd"] for v in venue_rows), 2) if reported else None,
        "short_usd": round(sum(v["short_usd"] for v in venue_rows), 2) if reported else None,
        "venues": venue_rows,
        "hourly": hourly if reported else [],
        # The first and the current, partial buckets are not judged.
        "gap_hours": [h["t"] for h in hourly[1:-1] if h["events"] == 0] if reported else [],
        "top_symbols": [{"symbol": c, "long_usd": round(v["long"], 2), "short_usd": round(v["short"], 2)}
                        for c, v in ranked],
        "coins": sorted({m["base"] for m in markets.values()}),
    }
