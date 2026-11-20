"""Stage-1 Market Hotspot Scanner and Stage-2 Candidate Universe Filter + Evidence Freeze.

Reuses existing SigForge layer0/layer1/indicator primitives without modifying Frozen Zone
or frozen L4 components:
- Stage 1 (broad scan): single-call Binance Futures 24h ticker + premiumIndex + exchangeInfo,
  filtered by ``non_crypto_symbols`` and merged with local point-in-time stores
  (Hyperliquid positioning, Binance announcements, Free Research Sources, News Archive)
  strictly constrained to ``<= as_of_utc``.
- Stage 2 (hard gate + deep freeze): checks liquidity/spread/depth, bar completeness &
  freshness, announcement disqualifications, and multi-family confirmation. Surviving
  finalists receive deep derivatives/liquidation/on-chain enrichment and freeze into an
  atomic ``EvidenceItem`` bundle with SHA-256 fingerprint.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import math
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from sigforge.core.config.settings import VolumePingSettings, load_provider_env_settings
from sigforge.indicators import OHLCVSeries, atr, bb, detect_divergences, dmi, ema, macd, rsi
from sigforge.layer0_universe.research_universe import non_crypto_symbols
from sigforge.layer1_data.http_client import market_data_http_client
from sigforge.layer1_data.models import DataKind, DataQuery, OHLCVBar
from sigforge.layer1_data.sources.binance_announcements import exit_kind as announcement_exit_kind
from sigforge.layer1_data.sources.binance_derivatives import BinanceDerivativesSource
from sigforge.layer1_data.sources.coinalyze.derivatives import CoinalyzeDerivativesSource
from sigforge.layer1_data.sources.news import mentions_asset
from sigforge.layer2_factor.volume_ping import compute_volume_ping
from sigforge.application.target_discovery.minute_hydration import symbol_minute_coverage
from sigforge.application.target_discovery.models import (
    DEFAULT_FINALIST_LIMIT,
    DEFAULT_MAX_SPREAD_BPS,
    DEFAULT_MIN_QUOTE_VOL_24H,
    DEFAULT_MIN_TOP10_DEPTH_USDT,
    DEFAULT_SCAN_LIMIT,
    EvidenceItem,
    MAX_FINALIST_LIMIT,
    MAX_LATEST_BAR_LAG_SEC,
    MAX_SCAN_LIMIT,
    MIN_HOURLY_BARS,
    SourceProvenance,
    empty_rejection,
)

FAPI_BASE = "https://fapi.binance.com"
_OI_PERIOD_MS = 3_600_000


class DiscoveryFetcher(Protocol):
    """Injectable public market data transport for offline tests & live execution."""

    async def exchange_info(self) -> dict[str, Any]: ...
    async def tickers_24h(self) -> list[dict[str, Any]]: ...
    async def premium_index(self) -> list[dict[str, Any]]: ...
    async def klines(self, symbol: str, interval: str, limit: int, end_ms: int | None = None) -> list[list[Any]]: ...
    async def depth(self, symbol: str, limit: int = 10) -> dict[str, Any]: ...
    async def open_interest_hist(self, symbol: str, period: str = "1h", limit: int = 25) -> list[dict[str, Any]]: ...
    async def derivatives_ratios(self, symbol: str) -> dict[str, Any]: ...
    async def coinalyze_liquidations(self, symbol: str) -> dict[str, Any]: ...


class LiveDiscoveryFetcher:
    """Default async HTTP market fetcher using SigForge's configured proxy/SSL stack."""

    def __init__(self, *, coinalyze_api_key: str = "") -> None:
        self._coinalyze_key = coinalyze_api_key.strip()
        self._binance_deriv = BinanceDerivativesSource()
        self._coinalyze = CoinalyzeDerivativesSource(self._coinalyze_key)

    async def _get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        async with market_data_http_client(timeout=12.0) as client:
            resp = await client.get(url, params=params or {})
            resp.raise_for_status()
            return resp.json()

    async def exchange_info(self) -> dict[str, Any]:
        payload = await self._get_json(f"{FAPI_BASE}/fapi/v1/exchangeInfo")
        return payload if isinstance(payload, dict) else {}

    async def tickers_24h(self) -> list[dict[str, Any]]:
        payload = await self._get_json(f"{FAPI_BASE}/fapi/v1/ticker/24hr")
        return payload if isinstance(payload, list) else []

    async def premium_index(self) -> list[dict[str, Any]]:
        payload = await self._get_json(f"{FAPI_BASE}/fapi/v1/premiumIndex")
        return payload if isinstance(payload, list) else []

    async def klines(self, symbol: str, interval: str, limit: int, end_ms: int | None = None) -> list[list[Any]]:
        params: dict[str, Any] = {"symbol": symbol, "interval": interval, "limit": limit}
        if end_ms is not None:
            params["endTime"] = int(end_ms)
        payload = await self._get_json(f"{FAPI_BASE}/fapi/v1/klines", params=params)
        return payload if isinstance(payload, list) else []

    async def depth(self, symbol: str, limit: int = 10) -> dict[str, Any]:
        payload = await self._get_json(f"{FAPI_BASE}/fapi/v1/depth", params={"symbol": symbol, "limit": limit})
        return payload if isinstance(payload, dict) else {}

    async def open_interest_hist(self, symbol: str, period: str = "1h", limit: int = 25) -> list[dict[str, Any]]:
        try:
            payload = await self._get_json(
                f"{FAPI_BASE}/futures/data/openInterestHist",
                params={"symbol": symbol, "period": period, "limit": limit},
            )
            return payload if isinstance(payload, list) else []
        except Exception:  # noqa: BLE001
            return []

    async def derivatives_ratios(self, symbol: str) -> dict[str, Any]:
        try:
            return await self._binance_deriv.fetch(DataQuery(symbol=symbol, kind=DataKind.DERIVATIVES))
        except Exception as exc:  # noqa: BLE001
            return {"status": "fetch_failed", "reason": str(exc)}

    async def coinalyze_liquidations(self, symbol: str) -> dict[str, Any]:
        if not self._coinalyze_key:
            return {"status": "skipped", "reason": "missing_api_key"}
        try:
            return await self._coinalyze.fetch(DataQuery(symbol=symbol, kind=DataKind.DERIVATIVES))
        except Exception as exc:  # noqa: BLE001
            return {"status": "fetch_failed", "reason": str(exc)}


def _f(val: Any) -> float | None:
    try:
        out = float(val)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _percentile_ranks(values: list[float]) -> list[float]:
    n = len(values)
    if n <= 1:
        return [50.0] * n
    order = sorted(range(n), key=lambda i: values[i])
    ranks = [0.0] * n
    for pos, idx in enumerate(order):
        ranks[idx] = round(100.0 * pos / (n - 1), 2)
    return ranks


def _load_hyperliquid_context(data_dir: Path, as_of: datetime) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Read PIT smart & whale cohort positioning from ``hyperliquid/positioning.db`` <= as_of."""
    db_path = data_dir / "hyperliquid" / "positioning.db"
    if not db_path.is_file():
        return {}, {"status": "UNAVAILABLE", "reason": "positioning.db missing"}
    as_of_iso = as_of.isoformat()
    since_24h = (as_of - timedelta(hours=24)).isoformat()
    try:
        with sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True) as conn:
            latest_row = conn.execute(
                "SELECT snapshot_at FROM snapshots WHERE snapshot_at <= ? ORDER BY snapshot_at DESC LIMIT 1",
                (as_of_iso,),
            ).fetchone()
            if not latest_row:
                return {}, {"status": "UNAVAILABLE", "reason": "no snapshot <= as_of"}
            latest_ts = str(latest_row[0])
            prev_row = conn.execute(
                "SELECT snapshot_at FROM snapshots WHERE snapshot_at <= ? ORDER BY snapshot_at DESC LIMIT 1",
                (since_24h,),
            ).fetchone()
            prev_ts = str(prev_row[0]) if prev_row else None

            cur_rows = conn.execute(
                "SELECT cohort, coin, long_notional, short_notional, net_notional, n_long, n_short, weighted_leverage "
                "FROM cohort_positioning WHERE snapshot_at = ?",
                (latest_ts,),
            ).fetchall()
            prev_map: dict[tuple[str, str], float] = {}
            if prev_ts:
                for cohort, coin, net_notional in conn.execute(
                    "SELECT cohort, coin, net_notional FROM cohort_positioning WHERE snapshot_at = ?",
                    (prev_ts,),
                ).fetchall():
                    prev_map[(str(cohort), str(coin).upper())] = float(net_notional or 0.0)
    except sqlite3.Error as exc:
        return {}, {"status": "UNAVAILABLE", "reason": str(exc)}

    out: dict[str, dict[str, Any]] = {}
    for cohort, coin, long_n, short_n, net_n, n_long, n_short, w_lev in cur_rows:
        sym = str(coin).upper()
        slot = out.setdefault(sym, {"snapshot_at": latest_ts, "prev_snapshot_at": prev_ts})
        long_v, short_v, net_v = float(long_n or 0.0), float(short_n or 0.0), float(net_n or 0.0)
        gross = long_v + short_v
        prev_net = prev_map.get((str(cohort), sym))
        slot[str(cohort)] = {
            "long_notional": long_v,
            "short_notional": short_v,
            "net_notional": net_v,
            "net_ratio": round(net_v / gross, 4) if gross > 0 else 0.0,
            "net_shift_24h_usd": round(net_v - prev_net, 2) if prev_net is not None else None,
            "n_long": int(n_long or 0),
            "n_short": int(n_short or 0),
            "weighted_leverage": _f(w_lev),
        }

    lag_sec = max(0.0, (as_of - datetime.fromisoformat(latest_ts.replace("Z", "+00:00"))).total_seconds())
    return out, {"status": "FULL" if lag_sec <= 7200 else "STALE", "snapshot_at": latest_ts, "lag_sec": round(lag_sec, 1)}


def _load_announcements_context(
    data_dir: Path,
    as_of: datetime,
    active_symbols: set[str],
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Detect delist/monitoring risk exits and recent new listings <= as_of."""
    db_path = data_dir / "announcements" / "binance.db"
    if not db_path.is_file():
        return {}, {"status": "UNAVAILABLE", "reason": "announcements/binance.db missing"}
    as_of_ms = int(as_of.timestamp() * 1000)
    recent_30d_ms = int((as_of - timedelta(days=30)).timestamp() * 1000)
    per_sym: dict[str, dict[str, Any]] = {}
    latest_ms = 0
    try:
        with sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True) as conn:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(announcements)").fetchall()}
            has_body = "body_symbols" in cols
            sel = (
                "SELECT title, release_ms, symbols, body_symbols, catalog_id FROM announcements "
                "WHERE release_ms <= ? AND release_ms >= ? ORDER BY release_ms DESC"
                if has_body
                else "SELECT title, release_ms, symbols, '[]', catalog_id FROM announcements "
                "WHERE release_ms <= ? AND release_ms >= ? ORDER BY release_ms DESC"
            )
            rows = conn.execute(sel, (as_of_ms, recent_30d_ms)).fetchall()
    except sqlite3.Error as exc:
        return {}, {"status": "UNAVAILABLE", "reason": str(exc)}

    for title, rel_ms, syms_raw, body_raw, cat_id in rows:
        latest_ms = max(latest_ms, int(rel_ms or 0))
        kind = announcement_exit_kind(str(title or ""))
        syms: set[str] = set()
        for raw_json in (syms_raw, body_raw):
            try:
                parsed = json.loads(raw_json or "[]")
                if isinstance(parsed, list):
                    for item in parsed:
                        s = str(item).upper()
                        if s in active_symbols:
                            syms.add(s)
                        elif f"{s}USDT" in active_symbols:
                            syms.add(f"{s}USDT")
            except ValueError:
                continue
        rel_iso = datetime.fromtimestamp(int(rel_ms) / 1000.0, tz=timezone.utc).isoformat()
        for s in syms:
            entry = per_sym.setdefault(s, {"exit_alerts": [], "listings": []})
            if kind is not None:
                entry["exit_alerts"].append({"kind": kind, "title": str(title)[:140], "at": rel_iso})
            elif int(cat_id or 0) == 48 or "Futures Will Launch" in str(title or ""):
                entry["listings"].append({"title": str(title)[:140], "at": rel_iso})

    return per_sym, {
        "status": "FULL",
        "fetched_at": datetime.fromtimestamp(latest_ms / 1000.0, tz=timezone.utc).isoformat() if latest_ms else None,
    }


def _match_symbol_in_title(title: str, symbol: str, base_asset: str) -> bool:
    if mentions_asset(title, symbol):
        return True
    if len(base_asset) >= 3 and re.search(rf"\b{re.escape(base_asset)}\b", title.upper()):
        return True
    return False


def _load_news_and_attention(
    data_dir: Path,
    as_of: datetime,
    active_bases: dict[str, str],  # symbol -> base_asset
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Load local point-in-time news archive (<= as_of) + CoinGecko trending + Wiki views."""
    per_sym: dict[str, dict[str, Any]] = {}
    meta: dict[str, Any] = {"news_status": "UNAVAILABLE", "trending_status": "UNAVAILABLE", "wiki_status": "UNAVAILABLE"}
    as_of_iso = as_of.isoformat()
    since_72h_iso = (as_of - timedelta(hours=72)).isoformat()
    since_24h_iso = (as_of - timedelta(hours=24)).isoformat()

    news_db = data_dir / "news_archive.db"
    if news_db.is_file():
        try:
            with sqlite3.connect(f"file:{news_db.as_posix()}?mode=ro", uri=True) as conn:
                rows = conn.execute(
                    "SELECT symbol, title, source, published_at, archived_at FROM news_archive "
                    "WHERE archived_at <= ? AND COALESCE(published_at, archived_at) >= ? ORDER BY id DESC LIMIT 400",
                    (as_of_iso, since_72h_iso),
                ).fetchall()
            latest_news_at = rows[0][4] if rows else None
            meta["news_status"] = "FULL" if rows else "PARTIAL"
            meta["news_fetched_at"] = latest_news_at
            for sym_col, title, source, pub_at, arch_at in rows:
                pub_str = str(pub_at or arch_at or "")
                is_24h = pub_str >= since_24h_iso
                row_sym = str(sym_col or "").upper()
                matched_syms = [
                    sym for sym, base in active_bases.items()
                    if row_sym in (sym, f"{base}/USDT", base) or _match_symbol_in_title(str(title or ""), sym, base)
                ]
                for sym in matched_syms:
                    slot = per_sym.setdefault(sym, {"headlines_24h": 0, "headlines_72h": 0, "headlines": []})
                    slot["headlines_72h"] += 1
                    if is_24h:
                        slot["headlines_24h"] += 1
                    if len(slot["headlines"]) < 4:
                        slot["headlines"].append({"title": str(title)[:140], "source": str(source or ""), "at": pub_str})
        except sqlite3.Error:
            pass

    free_db = data_dir / "research_sources" / "free_sources.db"
    if free_db.is_file():
        try:
            with sqlite3.connect(f"file:{free_db.as_posix()}?mode=ro", uri=True) as conn:
                snap = conn.execute(
                    "SELECT snapshot_at FROM coingecko_trending WHERE snapshot_at <= ? ORDER BY snapshot_at DESC LIMIT 1",
                    (as_of_iso,),
                ).fetchone()
                if snap:
                    snap_ts = str(snap[0])
                    meta["trending_status"] = "FULL"
                    meta["trending_at"] = snap_ts
                    for rank, cg_sym in conn.execute(
                        "SELECT rank, symbol FROM coingecko_trending WHERE snapshot_at = ?", (snap_ts,)
                    ).fetchall():
                        b = str(cg_sym or "").upper()
                        for sym, base in active_bases.items():
                            if base == b:
                                per_sym.setdefault(sym, {"headlines_24h": 0, "headlines_72h": 0, "headlines": []})[
                                    "trending_rank"
                                ] = int(rank)
                # Wikipedia 7d surge
                end_day = as_of.date().isoformat()
                start_day = (as_of.date() - timedelta(days=10)).isoformat()
                wiki_rows = conn.execute(
                    "SELECT asset, day, views FROM wiki_pageviews WHERE day >= ? AND day <= ? ORDER BY asset, day",
                    (start_day, end_day),
                ).fetchall()
                if wiki_rows:
                    meta["wiki_status"] = "PARTIAL"
                    by_asset: dict[str, list[int]] = {}
                    for asset, _, views in wiki_rows:
                        by_asset.setdefault(str(asset).upper(), []).append(int(views or 0))
                    for base, vals in by_asset.items():
                        if len(vals) >= 4:
                            med = sorted(vals[:-1])[len(vals[:-1]) // 2]
                            ratio = round(vals[-1] / med, 2) if med > 0 else None
                            for sym, b in active_bases.items():
                                if b == base and ratio is not None:
                                    per_sym.setdefault(sym, {"headlines_24h": 0, "headlines_72h": 0, "headlines": []})[
                                        "wiki_surge_ratio"
                                    ] = ratio
        except sqlite3.Error:
            pass
    return per_sym, meta


async def collect_stage1_hotspots(
    fetcher: DiscoveryFetcher,
    *,
    data_dir: Path,
    as_of: datetime,
    scan_limit: int = DEFAULT_SCAN_LIMIT,
) -> dict[str, Any]:
    """Run broad market attention & anomaly scan across all Binance COIN perpetuals."""
    ex_info, tickers, premiums = await asyncio.gather(
        fetcher.exchange_info(),
        fetcher.tickers_24h(),
        fetcher.premium_index(),
    )
    info_rows: list[tuple[str, str | None, str | None]] = []
    symbol_meta: dict[str, dict[str, Any]] = {}
    for entry in ex_info.get("symbols") or []:
        if not isinstance(entry, dict):
            continue
        sym = str(entry.get("symbol") or "").upper()
        ctype = entry.get("contractType")
        utype = entry.get("underlyingType")
        status = str(entry.get("status") or "").upper()
        quote = str(entry.get("quoteAsset") or "").upper()
        info_rows.append((sym, ctype, utype))
        if sym and status == "TRADING" and quote == "USDT":
            tick_size = None
            for flt in entry.get("filters") or []:
                if isinstance(flt, dict) and flt.get("filterType") == "PRICE_FILTER":
                    tick_size = flt.get("tickSize")
            symbol_meta[sym] = {
                "symbol": sym,
                "base_asset": str(entry.get("baseAsset") or sym.removesuffix("USDT")).upper(),
                "onboard_ms": int(entry.get("onboardDate") or 0),
                "tick_size": str(tick_size) if tick_size else "0.0001",
            }

    excluded = non_crypto_symbols(info_rows)
    active_meta = {s: m for s, m in symbol_meta.items() if s not in excluded}
    non_crypto_excluded = len(symbol_meta) - len(active_meta)

    ticker_map = {str(t.get("symbol") or "").upper(): t for t in tickers if isinstance(t, dict)}
    premium_map = {str(p.get("symbol") or "").upper(): p for p in premiums if isinstance(p, dict)}

    active_bases = {s: m["base_asset"] for s, m in active_meta.items()}
    hl_map, hl_meta = _load_hyperliquid_context(data_dir, as_of)
    ann_map, ann_meta = _load_announcements_context(data_dir, as_of, set(active_meta))
    att_map, att_meta = _load_news_and_attention(data_dir, as_of, active_bases)

    raw_rows: list[dict[str, Any]] = []
    for sym, meta in active_meta.items():
        tk = ticker_map.get(sym)
        if not tk:
            continue
        qv = _f(tk.get("quoteVolume")) or 0.0
        last_p = _f(tk.get("lastPrice"))
        high_p = _f(tk.get("highPrice"))
        low_p = _f(tk.get("lowPrice"))
        chg_pct = _f(tk.get("priceChangePercent")) or 0.0
        intraday_range_pct = ((high_p - low_p) / low_p * 100.0) if (high_p and low_p and low_p > 0) else 0.0
        prem = premium_map.get(sym, {})
        funding = _f(prem.get("lastFundingRate"))
        base = meta["base_asset"]
        hl = hl_map.get(base, {})
        smart_shift = abs(float((hl.get("smart") or {}).get("net_shift_24h_usd") or 0.0))
        whale_shift = abs(float((hl.get("whale") or {}).get("net_shift_24h_usd") or 0.0))
        att = att_map.get(sym, {})
        ann = ann_map.get(sym, {})
        raw_rows.append(
            {
                **meta,
                "quote_volume_24h": qv,
                "last_price": last_p,
                "price_change_pct_24h": chg_pct,
                "abs_return_24h": abs(chg_pct),
                "intraday_range_pct_24h": round(intraday_range_pct, 2),
                "trade_count_24h": int(_f(tk.get("count")) or 0),
                "funding_rate": funding,
                "abs_funding_rate": abs(funding or 0.0),
                "hl": hl,
                "hl_shift_usd": max(smart_shift, whale_shift),
                "attention": att,
                "announcements": ann,
                "onboard_days": (
                    max(0.0, (as_of.timestamp() * 1000 - meta["onboard_ms"]) / 86_400_000.0)
                    if meta["onboard_ms"] > 0
                    else 999.0
                ),
            }
        )

    if not raw_rows:
        return {
            "total_fapi_perps": len(active_meta),
            "non_crypto_excluded": non_crypto_excluded,
            "hotspots": [],
            "all_rows": [],
            "meta": {"hl": hl_meta, "ann": ann_meta, "att": att_meta},
        }

    r_qv = _percentile_ranks([r["quote_volume_24h"] for r in raw_rows])
    r_ret = _percentile_ranks([r["abs_return_24h"] for r in raw_rows])
    r_rng = _percentile_ranks([r["intraday_range_pct_24h"] for r in raw_rows])
    r_fund = _percentile_ranks([r["abs_funding_rate"] for r in raw_rows])
    r_hl = _percentile_ranks([r["hl_shift_usd"] for r in raw_rows])

    for i, row in enumerate(raw_rows):
        att = row["attention"]
        ann = row["announcements"]
        cat_bonus = 0.0
        if att.get("trending_rank"):
            cat_bonus += max(4.0, 16.0 - float(att["trending_rank"]))
        cat_bonus += min(12.0, float(att.get("headlines_24h") or 0) * 4.0)
        if att.get("wiki_surge_ratio") and att["wiki_surge_ratio"] >= 1.3:
            cat_bonus += 6.0
        if ann.get("listings"):
            cat_bonus += 8.0
        if row["hl_shift_usd"] > 0:
            cat_bonus += 0.12 * r_hl[i]
        hotspot = (
            0.30 * r_qv[i]
            + 0.25 * r_rng[i]
            + 0.20 * r_ret[i]
            + 0.13 * r_fund[i]
            + min(25.0, cat_bonus)
        )
        row["hotspot_score"] = round(min(100.0, hotspot), 2)
        row["rank_quote_vol_pct"] = r_qv[i]
        row["rank_range_pct"] = r_rng[i]

    raw_rows.sort(key=lambda r: (r["hotspot_score"], r["quote_volume_24h"]), reverse=True)
    capped_scan = max(DEFAULT_FINALIST_LIMIT, min(MAX_SCAN_LIMIT, int(scan_limit)))
    return {
        "total_fapi_perps": len(active_meta),
        "non_crypto_excluded": non_crypto_excluded,
        "hotspots": raw_rows[:capped_scan],
        "all_rows": raw_rows,
        "meta": {"hl": hl_meta, "ann": ann_meta, "att": att_meta},
    }


def _bars_from_kline_arrays(raw: list[list[Any]]) -> OHLCVSeries:
    if not raw:
        empty = np.array([], dtype=np.float64)
        return OHLCVSeries(
            ts=np.array([], dtype=np.int64), open=empty, high=empty, low=empty, close=empty, volume=empty
        )
    ts = np.array([int(r[0]) for r in raw], dtype=np.int64)
    o = np.array([float(r[1]) for r in raw], dtype=np.float64)
    h = np.array([float(r[2]) for r in raw], dtype=np.float64)
    lo = np.array([float(r[3]) for r in raw], dtype=np.float64)
    c = np.array([float(r[4]) for r in raw], dtype=np.float64)
    v = np.array([float(r[5]) for r in raw], dtype=np.float64)
    qv = np.array([float(r[7]) for r in raw], dtype=np.float64) if len(raw[0]) > 7 else None
    return OHLCVSeries(ts=ts, open=o, high=h, low=lo, close=c, volume=v, quote_volume=qv)


def _compute_orderbook_metrics(book: dict[str, Any], price_fallback: float | None) -> dict[str, Any]:
    bids = book.get("bids") or []
    asks = book.get("asks") or []
    if not bids or not asks:
        return {"spread_bps": None, "depth_10_usdt": 0.0, "est_slippage_10k_bps": None}
    best_bid = _f(bids[0][0]) or 0.0
    best_ask = _f(asks[0][0]) or 0.0
    mid = 0.5 * (best_bid + best_ask) if (best_bid > 0 and best_ask > 0) else (price_fallback or 0.0)
    spread_bps = ((best_ask - best_bid) / mid * 10_000.0) if (mid > 0 and best_ask >= best_bid) else None
    bid_depth = sum((_f(p) or 0.0) * (_f(q) or 0.0) for p, q in bids[:10])
    ask_depth = sum((_f(p) or 0.0) * (_f(q) or 0.0) for p, q in asks[:10])
    min_side = min(bid_depth, ask_depth)
    # Approximate market-impact slippage for a 10,000 USDT test slice across top-10 ask levels
    rem = 10_000.0
    weighted = 0.0
    for p_raw, q_raw in asks[:10]:
        px, qty = _f(p_raw) or 0.0, _f(q_raw) or 0.0
        lvl_usd = px * qty
        take = min(rem, lvl_usd)
        weighted += take * px
        rem -= take
        if rem <= 1e-6:
            break
    est_slip = None
    if rem <= 1e-6 and mid > 0:
        avg_fill = weighted / 10_000.0
        est_slip = max(0.0, (avg_fill - mid) / mid * 10_000.0)
    return {
        "spread_bps": round(spread_bps, 2) if spread_bps is not None else None,
        "depth_10_usdt": round(min_side, 2),
        "bid_depth_10_usdt": round(bid_depth, 2),
        "ask_depth_10_usdt": round(ask_depth, 2),
        "est_slippage_10k_bps": round(est_slip, 2) if est_slip is not None else None,
    }


def _compute_structure_features(k1h_raw: list[list[Any]], k15m_raw: list[list[Any]], k1m_raw: list[list[Any]], *, vol_24h: float, btc_price: float, as_of_ms: int) -> dict[str, Any]:
    s1h = _bars_from_kline_arrays(k1h_raw)
    s15m = _bars_from_kline_arrays(k15m_raw)
    n1h = len(s1h.close)
    if n1h < 20:
        return {"bars_1h": n1h, "latest_lag_sec": None}

    latest_close_ms = int(s1h.ts[-1]) + 3_600_000
    latest_lag_sec = max(0.0, (as_of_ms - latest_close_ms) / 1000.0)
    span_hours = max(1, round((int(s1h.ts[-1]) - int(s1h.ts[0])) / 3_600_000) + 1)
    gap_ratio = max(0.0, 1.0 - n1h / span_hours)

    atr_arr = atr(s1h.high, s1h.low, s1h.close, 14)
    valid_atr = atr_arr[np.isfinite(atr_arr)]
    cur_atr = float(valid_atr[-1]) if len(valid_atr) else 0.0
    cur_close = float(s1h.close[-1])
    atr_pct_1h = (cur_atr / cur_close * 100.0) if cur_close > 0 else 0.0
    med_atr = float(np.median(valid_atr[-72:])) if len(valid_atr) >= 14 else cur_atr
    atr_expansion = (cur_atr / med_atr) if med_atr > 0 else 1.0

    dmi_res = dmi(s1h.high, s1h.low, s1h.close, di_length=14, adx_smoothing=14)
    adx_val = float(dmi_res.adx[-1]) if len(dmi_res.adx) and np.isfinite(dmi_res.adx[-1]) else None
    plus_di = float(dmi_res.plus_di[-1]) if len(dmi_res.plus_di) and np.isfinite(dmi_res.plus_di[-1]) else None
    minus_di = float(dmi_res.minus_di[-1]) if len(dmi_res.minus_di) and np.isfinite(dmi_res.minus_di[-1]) else None

    ema20_1h = ema(s1h.close, 20)
    ema50_1h = ema(s1h.close, 50)
    rsi1h = rsi(s1h.close, 14)
    macd1h = macd(s1h.close, 12, 26, 9)
    bb1h = bb(s1h.close, 20, 2.0)

    # Spike/manipulation check: tail wicks vs true candle body over last 24 1h bars
    last24_rng = np.maximum(s1h.high[-24:] - s1h.low[-24:], 1e-12)
    last24_body = np.abs(s1h.close[-24:] - s1h.open[-24:])
    wick_ratio_24h = float(np.mean((last24_rng - last24_body) / last24_rng))

    # Divergences on 15m & 1h (causal confirmed divergences inside recent 48 bars)
    recent_divs: list[str] = []
    for label, ser, ind_arr in (
        ("1h MACD", s1h, macd1h.histogram),
        ("1h RSI", s1h, rsi1h),
    ):
        for side in ("bullish", "bearish"):
            evs = detect_divergences(ser.high, ser.low, ind_arr, side=side, left=3, right=3)
            fresh = [e for e in evs if e.confirmed_index >= len(ser.close) - 18]
            if fresh:
                recent_divs.append(f"{label} {side}({len(fresh)})")
    if len(s15m.close) >= 50:
        macd15 = macd(s15m.close, 12, 26, 9)
        for side in ("bullish", "bearish"):
            evs = detect_divergences(s15m.high, s15m.low, macd15.histogram, side=side, left=3, right=3)
            if any(e.confirmed_index >= len(s15m.close) - 24 for e in evs):
                recent_divs.append(f"15m MACD {side}")

    # Volume ping on 1m bars
    bars_1m_models: list[OHLCVBar] = []
    for r in k1m_raw:
        if len(r) >= 10:
            bars_1m_models.append(
                OHLCVBar(
                    timestamp=int(r[0]),
                    open=float(r[1]),
                    high=float(r[2]),
                    low=float(r[3]),
                    close=float(r[4]),
                    volume=float(r[5]),
                    quote_volume=float(r[7]),
                    taker_buy_volume=float(r[9]),
                )
            )
    vp_ping = (
        compute_volume_ping(bars_1m_models, vol_24h_quote=vol_24h, btc_price=btc_price, settings=VolumePingSettings())
        if len(bars_1m_models) >= 5 and btc_price > 0 and vol_24h > 0
        else None
    )

    vol24_1h = float(np.sum(s1h.volume[-24:])) if len(s1h.volume) >= 24 else 0.0
    vol72_avg = float(np.mean(s1h.volume[-96:-24])) * 24.0 if len(s1h.volume) >= 96 else float(np.mean(s1h.volume)) * 24.0
    vol_surge_24h = (vol24_1h / vol72_avg) if vol72_avg > 0 else 1.0

    return {
        "bars_1h": n1h,
        "bars_15m": len(s15m.close),
        "bars_1m": len(bars_1m_models),
        "latest_lag_sec": round(latest_lag_sec, 1),
        "gap_ratio_1h": round(gap_ratio, 4),
        "atr_pct_1h": round(atr_pct_1h, 3),
        "atr_expansion_ratio": round(atr_expansion, 3),
        "adx_14_1h": round(adx_val, 2) if adx_val is not None else None,
        "plus_di": round(plus_di, 2) if plus_di is not None else None,
        "minus_di": round(minus_di, 2) if minus_di is not None else None,
        "ema20_gt_ema50_1h": (
            bool(ema20_1h[-1] > ema50_1h[-1])
            if np.isfinite(ema20_1h[-1]) and np.isfinite(ema50_1h[-1])
            else None
        ),
        "rsi_14_1h": round(float(rsi1h[-1]), 2) if np.isfinite(rsi1h[-1]) else None,
        "macd_hist_1h": round(float(macd1h.histogram[-1]), 6) if np.isfinite(macd1h.histogram[-1]) else None,
        "bb_bandwidth_1h": (
            round(float(bb1h.bandwidth[-1]), 4)
            if len(bb1h.bandwidth) and np.isfinite(bb1h.bandwidth[-1])
            else None
        ),
        "wick_ratio_24h": round(wick_ratio_24h, 3),
        "recent_divergences": recent_divs,
        "volume_surge_ratio_24h": round(vol_surge_24h, 2),
        "volume_ping_count": vp_ping.ping_count if vp_ping else 0,
        "volume_ping_net_pct": round(vp_ping.net_vol_1h_pct, 2) if vp_ping else 0.0,
        "volume_ping_alert": vp_ping.alert_level if vp_ping else "none",
    }


def _evaluate_hard_gates(
    cand: dict[str, Any],
    struct: dict[str, Any],
    book: dict[str, Any],
    *,
    min_quote_vol_24h: float,
    max_spread_bps: float,
    min_top10_depth_usdt: float,
) -> tuple[list[str], list[str]]:
    codes: list[str] = []
    reasons: list[str] = []

    ann = cand.get("announcements") or {}
    if ann.get("exit_alerts"):
        alerts = ann["exit_alerts"]
        codes.append("DISQUALIFIED_ANNOUNCEMENT")
        reasons.append(f"存在下架/风险监测公告: {alerts[0]['kind']} ({alerts[0]['title'][:60]})")

    qv = float(cand.get("quote_volume_24h") or 0.0)
    if qv < min_quote_vol_24h:
        codes.append("INSUFFICIENT_LIQUIDITY")
        reasons.append(f"24h 成交额 {qv / 1e6:.1f}M USDT 低于门槛 {min_quote_vol_24h / 1e6:.1f}M")

    spread = book.get("spread_bps")
    depth = float(book.get("depth_10_usdt") or 0.0)
    if spread is None or spread > max_spread_bps or depth < min_top10_depth_usdt:
        if "INSUFFICIENT_LIQUIDITY" not in codes:
            codes.append("INSUFFICIENT_LIQUIDITY")
        reasons.append(f"盘口流动性不达标 (点差 {spread} bps / 前10档单边深度 {depth:,.0f} USDT)")

    bars_1h = int(struct.get("bars_1h") or 0)
    lag = struct.get("latest_lag_sec")
    gap = float(struct.get("gap_ratio_1h") or 0.0)
    if bars_1h < MIN_HOURLY_BARS or lag is None or lag > MAX_LATEST_BAR_LAG_SEC or gap > 0.10:
        codes.append("POOR_DATA_QUALITY")
        reasons.append(f"K线数据质量不合格 (1h根数={bars_1h}, 延迟={lag}s, 缺口率={gap:.1%})")

    # Anti-single-signal hype gate: pure social buzz without price range, volume surge, or HL activity
    att = cand.get("attention") or {}
    has_social = bool(att.get("trending_rank") or (att.get("headlines_24h") or 0) > 0)
    vol_surge = float(struct.get("volume_surge_ratio_24h") or 1.0)
    atr_exp = float(struct.get("atr_expansion_ratio") or 1.0)
    if has_social and vol_surge < 1.15 and atr_exp < 1.10 and float(cand.get("abs_return_24h") or 0.0) < 3.0:
        codes.append("UNCONFIRMED_SINGLE_SIGNAL")
        reasons.append("仅社交媒体/热搜波动，缺少成交量与波动率扩张确认")

    return codes, reasons


def _build_evidence_bundle(
    cand: dict[str, Any],
    struct: dict[str, Any],
    book: dict[str, Any],
    oi_hist: list[dict[str, Any]],
    deriv_ratios: dict[str, Any],
    coinalyze_liq: dict[str, Any],
    minute_cov: dict[str, Any],
    as_of: datetime,
    meta: dict[str, Any],
) -> tuple[list[EvidenceItem], list[SourceProvenance], str]:
    """Assemble strictly attributed EvidenceItems (E01..) + provenance + SHA-256 fingerprint."""
    as_of_iso = as_of.isoformat()
    lag_1h = struct.get("latest_lag_sec")
    items: list[EvidenceItem] = []
    idx = 1

    def add(domain: str, label: str, summary: str, source: str, val: Any, *, fetched: str = as_of_iso, lag: float | None = None, polarity: str = "neutral") -> None:
        nonlocal idx
        items.append(
            EvidenceItem(
                evidence_id=f"E{idx:02d}",
                domain=domain,
                label=label,
                summary=summary,
                source=source,
                fetched_at_utc=fetched,
                lag_sec=lag,
                value=val,
                polarity=polarity,
            )
        )
        idx += 1

    # --- CATALYST DOMAIN ---
    att = cand.get("attention") or {}
    ann = cand.get("announcements") or {}
    add(
        "catalyst",
        "24h 量能异动",
        f"24h 成交额 {cand['quote_volume_24h'] / 1e6:.1f}M USDT（较72h基线 {struct['volume_surge_ratio_24h']:.2f}x），1m 买盘脉冲 {struct['volume_ping_count']} 次（{struct['volume_ping_alert']}）",
        "binance_fapi+volume_ping",
        {"vol_surge": struct["volume_surge_ratio_24h"], "pings": struct["volume_ping_count"]},
        lag=lag_1h,
        polarity="support" if struct["volume_surge_ratio_24h"] >= 1.3 or struct["volume_ping_count"] >= 2 else "neutral",
    )
    if att.get("trending_rank") or (att.get("headlines_72h") or 0) > 0 or att.get("wiki_surge_ratio"):
        add(
            "catalyst",
            "舆情与关注度",
            f"72h 新闻 {att.get('headlines_72h', 0)} 条（24h={att.get('headlines_24h', 0)}），CoinGecko 热搜排名={att.get('trending_rank') or '--'}，Wiki 浏览倍数={att.get('wiki_surge_ratio') or '--'}",
            "news_archive+free_sources",
            {
                "headlines_24h": att.get("headlines_24h", 0),
                "headlines_72h": att.get("headlines_72h", 0),
                "trending_rank": att.get("trending_rank"),
                "wiki_surge_ratio": att.get("wiki_surge_ratio"),
            },
            fetched=str(meta["att"].get("news_fetched_at") or meta["att"].get("trending_at") or as_of_iso),
            polarity="support",
        )
    if ann.get("listings"):
        add(
            "catalyst",
            "Binance 近期上线/公告事件",
            ann["listings"][0]["title"],
            "announcements_binance",
            ann["listings"][0],
            fetched=ann["listings"][0]["at"],
            polarity="support",
        )

    # --- STRUCTURE DOMAIN ---
    add(
        "structure",
        "多周期波动率扩张",
        f"1h ATR 占比 {struct['atr_pct_1h']:.2f}%（相对72h中位数扩张 {struct['atr_expansion_ratio']:.2f}x），24h振幅 {cand['intraday_range_pct_24h']:.2f}%",
        "binance_futures_ohlcv",
        {"atr_pct": struct["atr_pct_1h"], "atr_expansion": struct["atr_expansion_ratio"], "range_24h": cand["intraday_range_pct_24h"]},
        lag=lag_1h,
        polarity="support" if struct["atr_expansion_ratio"] >= 1.15 else "neutral",
    )
    adx = struct.get("adx_14_1h")
    add(
        "structure",
        "趋势与动能结构",
        f"ADX(14)={adx if adx is not None else '--'}，EMA20{'>' if struct.get('ema20_gt_ema50_1h') else '<='}EMA50，1h RSI={struct.get('rsi_14_1h')}",
        "binance_futures_ohlcv",
        {"adx": adx, "ema20_gt_50": struct.get("ema20_gt_ema50_1h"), "rsi_1h": struct.get("rsi_14_1h")},
        lag=lag_1h,
        polarity="support" if adx is not None and adx >= 22 else "neutral",
    )
    if struct.get("recent_divergences"):
        add(
            "structure",
            "因果价格/指标背离信号",
            f"近期触发因果背离结构: {', '.join(struct['recent_divergences'])}",
            "indicators.detect_divergences",
            struct["recent_divergences"],
            lag=lag_1h,
            polarity="support",
        )

    # --- DERIVATIVES DOMAIN ---
    oi_chg_24h_pct = None
    if len(oi_hist) >= 2:
        first_oi = _f(oi_hist[0].get("sumOpenInterestValue")) or _f(oi_hist[0].get("sumOpenInterest"))
        last_oi = _f(oi_hist[-1].get("sumOpenInterestValue")) or _f(oi_hist[-1].get("sumOpenInterest"))
        if first_oi and first_oi > 0 and last_oi is not None:
            oi_chg_24h_pct = round((last_oi - first_oi) / first_oi * 100.0, 2)
    funding_bps = round(float(cand.get("funding_rate") or 0.0) * 10_000.0, 2)
    taker_ratio = _f(deriv_ratios.get("taker_buy_sell_ratio"))
    top_ls = _f(deriv_ratios.get("top_trader_long_short_ratio"))
    global_ls = _f(deriv_ratios.get("long_short_ratio"))
    add(
        "derivatives",
        "持仓量与资金费率结构",
        f"24h OI 变化 {oi_chg_24h_pct if oi_chg_24h_pct is not None else '--'}%，当期资金费率 {funding_bps:+.2f} bps",
        "binance_fapi+premiumIndex",
        {"oi_chg_24h_pct": oi_chg_24h_pct, "funding_bps": funding_bps},
        polarity="support" if oi_chg_24h_pct is not None and abs(oi_chg_24h_pct) >= 5.0 else "neutral",
    )
    add(
        "derivatives",
        "多空比与主动成交失衡",
        f"Taker 买/卖比 {taker_ratio if taker_ratio is not None else '--'}，大户多空比 {top_ls if top_ls is not None else '--'} vs 全网散户 {global_ls if global_ls is not None else '--'}",
        "binance_derivatives",
        {"taker_ratio": taker_ratio, "top_ls": top_ls, "global_ls": global_ls},
        polarity="support" if taker_ratio and (taker_ratio > 1.15 or taker_ratio < 0.85) else "neutral",
    )
    liq_long = _f(coinalyze_liq.get("liquidation_long_usd"))
    liq_short = _f(coinalyze_liq.get("liquidation_short_usd"))
    if liq_long is not None or liq_short is not None:
        total_liq = (liq_long or 0.0) + (liq_short or 0.0)
        add(
            "derivatives",
            "24h 合约清算清洗",
            f"24h 累计清算 ${total_liq / 1e6:.2f}M（多单 ${(liq_long or 0)/1e6:.2f}M / 空单 ${(liq_short or 0)/1e6:.2f}M）",
            "coinalyze",
            {"long_usd": liq_long, "short_usd": liq_short, "total_usd": total_liq},
            polarity="support" if total_liq >= 500_000 else "neutral",
        )

    # --- ONCHAIN & WHALE DOMAIN ---
    hl = cand.get("hl") or {}
    smart = hl.get("smart")
    whale = hl.get("whale")
    if smart or whale:
        s_ratio = (smart or {}).get("net_ratio")
        s_shift = (smart or {}).get("net_shift_24h_usd")
        s_shift_str = f"${s_shift:,.0f}" if s_shift is not None else "N/A"
        w_ratio = (whale or {}).get("net_ratio")
        add(
            "onchain_whale",
            "Hyperliquid 鲸鱼与聪明钱仓位",
            f"Smart cohort 净敞口比 {s_ratio if s_ratio is not None else '--'}（24h变动 {s_shift_str}）| Whale 净敞口比 {w_ratio if w_ratio is not None else '--'}",
            "hyperliquid_positioning",
            {"smart": smart, "whale": whale},
            fetched=str(hl.get("snapshot_at") or as_of_iso),
            lag=meta["hl"].get("lag_sec"),
            polarity="support" if abs(float(s_shift or 0.0)) >= 100_000 else "neutral",
        )

    # --- FEASIBILITY DOMAIN ---
    add(
        "feasibility",
        "盘口深度与执行滑点",
        f"BBO 点差 {book['spread_bps']} bps，前10档单边深度 ${book['depth_10_usdt']:,.0f}，1万U估算滑点 {book.get('est_slippage_10k_bps') or '--'} bps",
        "binance_orderbook_depth10",
        book,
        polarity="support" if (book["spread_bps"] or 99) <= 5.0 and book["depth_10_usdt"] >= 100_000 else "neutral",
    )
    add(
        "feasibility",
        "1m 历史回测库状态",
        (
            f"已入库 {minute_cov['rows']:,} 根1m K线 ({minute_cov['first']}~{minute_cov['last']})"
            if minute_cov.get("rows", 0) > 0
            else "暂未入库（已允许按需通过 Binance Data Vision 自动拉取 SHA-256 校验 1m 历史）"
        ),
        "minute_klines_db",
        minute_cov,
        polarity="support" if not minute_cov.get("needs_hydration") else "neutral",
    )

    # --- RISK CRITIQUE DOMAIN ---
    wick = float(struct.get("wick_ratio_24h") or 0.0)
    if wick >= 0.72:
        add(
            "risk",
            "高影线插针噪音预警",
            f"近24h影线占振幅均值比例达 {wick:.1%}，频繁上下插针易打穿窄止损",
            "ohlcv_microstructure",
            wick,
            polarity="objection",
        )
    if abs(funding_bps) >= 6.0:
        add(
            "risk",
            "资金费率拥挤挤压风险",
            f"资金费率绝对值达 {abs(funding_bps):.2f} bps（存在{'多头过热踩踏' if funding_bps > 0 else '空头逼空'}风险）",
            "binance_premiumIndex",
            funding_bps,
            polarity="objection",
        )
    if (taker_ratio and taker_ratio > 1.25) and (global_ls and global_ls > 1.8) and (smart and (smart.get("net_ratio") or 0) < -0.2):
        add(
            "risk",
            "散户追多 vs 聪明钱净空背离",
            "散户多空比与主动买量偏高，但 Hyperliquid Smart 队列净头寸偏空",
            "cross_flow_critique",
            {"global_ls": global_ls, "smart_net_ratio": smart.get("net_ratio")},
            polarity="objection",
        )
    if cand.get("onboard_days", 999.0) < 30.0:
        add(
            "risk",
            "次新合约历史窗口较短",
            f"合约仅上线 {cand['onboard_days']:.0f} 天，长周期历史回测样本有限",
            "binance_exchangeInfo",
            cand["onboard_days"],
            polarity="objection",
        )
    if not any(i.domain == "risk" for i in items):
        add(
            "risk",
            "微结构与费率安检基线",
            f"24h 影线噪比 {wick:.2f}，1h ATR={struct['atr_pct_1h']:.2f}%，当前费率 {funding_bps:+.2f} bps，合约上线 {cand.get('onboard_days', 0):.0f} 天",
            "binance_futures_ohlcv+premiumIndex",
            {"wick_ratio_24h": wick, "atr_pct_1h": struct["atr_pct_1h"], "funding_bps": funding_bps},
            lag=lag_1h,
            polarity="neutral",
        )

    provenance = [
        SourceProvenance("binance_fapi_24hr", "catalyst+feasibility", "FULL", as_of_iso, 0.0, "全市场实时Ticker与深度"),
        SourceProvenance("binance_futures_ohlcv", "structure", "FULL" if (lag_1h or 0) <= 3600 else "STALE", as_of_iso, lag_1h, f"1h={struct['bars_1h']}根 / 15m={struct['bars_15m']}根"),
        SourceProvenance("binance_derivatives", "derivatives", "FULL" if taker_ratio is not None else "PARTIAL", as_of_iso, 0.0, "Binance多空比与主动买卖比"),
        SourceProvenance(
            "coinalyze_liquidations",
            "derivatives",
            "FULL" if (liq_long is not None or liq_short is not None) else "UNAVAILABLE",
            as_of_iso if (liq_long is not None or liq_short is not None) else None,
            None,
            "Coinalyze 24h合约爆仓历史" if (liq_long is not None or liq_short is not None) else str(coinalyze_liq.get("reason") or "无覆盖"),
        ),
        SourceProvenance(
            "hyperliquid_positioning",
            "onchain_whale",
            "FULL" if (smart or whale) else "UNAVAILABLE",
            str(hl.get("snapshot_at")) if (smart or whale) else None,
            meta["hl"].get("lag_sec") if (smart or whale) else None,
            "Hyperliquid Smart/Whale 队列仓位" if (smart or whale) else "该币种未在 Hyperliquid 跟踪列或库不可用",
        ),
        SourceProvenance(
            "news_archive+free_sources",
            "catalyst",
            "FULL" if (att.get("headlines_72h") or att.get("trending_rank")) else "PARTIAL",
            str(meta["att"].get("news_fetched_at") or meta["att"].get("trending_at") or ""),
            None,
            f"72h新闻={att.get('headlines_72h', 0)}条, trending={att.get('trending_rank') or '无'}",
        ),
    ]

    bundle_bytes = json.dumps(
        {"symbol": cand["symbol"], "as_of": as_of_iso, "items": [i.to_dict() for i in items]},
        sort_keys=True,
        ensure_ascii=False,
    ).encode("utf-8")
    digest = hashlib.sha256(bundle_bytes).hexdigest()
    return items, provenance, digest


async def run_stage1_and_stage2(
    fetcher: DiscoveryFetcher,
    *,
    data_dir: Path,
    as_of: datetime,
    scan_limit: int = DEFAULT_SCAN_LIMIT,
    finalist_limit: int = DEFAULT_FINALIST_LIMIT,
    min_quote_vol_24h: float = DEFAULT_MIN_QUOTE_VOL_24H,
    max_spread_bps: float = DEFAULT_MAX_SPREAD_BPS,
    min_top10_depth_usdt: float = DEFAULT_MIN_TOP10_DEPTH_USDT,
) -> dict[str, Any]:
    """Execute Stage 1 wide hotspot scan + Stage 2 deterministic filtering & snapshot freeze."""
    stage1 = await collect_stage1_hotspots(fetcher, data_dir=data_dir, as_of=as_of, scan_limit=scan_limit)
    hotspots: list[dict[str, Any]] = stage1["hotspots"]
    btc_row = next((r for r in stage1["all_rows"] if r["symbol"] == "BTCUSDT"), None)
    btc_price = float((btc_row or {}).get("last_price") or 0.0)
    as_of_ms = int(as_of.timestamp() * 1000)

    sem = asyncio.Semaphore(5)

    async def inspect_one(cand: dict[str, Any]) -> dict[str, Any]:
        sym = cand["symbol"]
        async with sem:
            k1h, k15m, k1m, book, oi_hist, ratios = await asyncio.gather(
                fetcher.klines(sym, "1h", 120, end_ms=as_of_ms),
                fetcher.klines(sym, "15m", 120, end_ms=as_of_ms),
                fetcher.klines(sym, "1m", 65, end_ms=as_of_ms),
                fetcher.depth(sym, 10),
                fetcher.open_interest_hist(sym, "1h", 25),
                fetcher.derivatives_ratios(sym),
            )
        struct = _compute_structure_features(
            k1h, k15m, k1m, vol_24h=cand["quote_volume_24h"], btc_price=btc_price, as_of_ms=as_of_ms
        )
        book_metrics = _compute_orderbook_metrics(book, cand.get("last_price"))
        codes, reasons = _evaluate_hard_gates(
            cand,
            struct,
            book_metrics,
            min_quote_vol_24h=min_quote_vol_24h,
            max_spread_bps=max_spread_bps,
            min_top10_depth_usdt=min_top10_depth_usdt,
        )
        return {
            "cand": cand,
            "struct": struct,
            "book": book_metrics,
            "oi_hist": oi_hist,
            "ratios": ratios,
            "codes": codes,
            "reasons": reasons,
        }

    inspected = await asyncio.gather(*(inspect_one(c) for c in hotspots))
    rejected: list[dict[str, Any]] = []
    passed: list[dict[str, Any]] = []
    for row in inspected:
        c = row["cand"]
        if row["codes"]:
            rejected.append(
                empty_rejection(
                    symbol=c["symbol"],
                    base_asset=c["base_asset"],
                    quote_volume_24h=c.get("quote_volume_24h"),
                    last_price=c.get("last_price"),
                    price_change_pct_24h=c.get("price_change_pct_24h"),
                    hotspot_score=c.get("hotspot_score"),
                    codes=row["codes"],
                    reasons=row["reasons"],
                )
            )
        else:
            passed.append(row)

    passed.sort(key=lambda r: (r["cand"]["hotspot_score"], r["book"]["depth_10_usdt"]), reverse=True)
    cap = max(1, min(MAX_FINALIST_LIMIT, int(finalist_limit)))
    survivors = passed[:cap]
    for extra in passed[cap:]:
        c = extra["cand"]
        rejected.append(
            empty_rejection(
                symbol=c["symbol"],
                base_asset=c["base_asset"],
                quote_volume_24h=c.get("quote_volume_24h"),
                last_price=c.get("last_price"),
                price_change_pct_24h=c.get("price_change_pct_24h"),
                hotspot_score=c.get("hotspot_score"),
                codes=["RANK_CUTOFF"],
                reasons=[f"通过流动性/数据硬门禁，但异动评分未进前 {cap} 名复试席位"],
            )
        )

    # Enrich surviving finalists with rate-limited Coinalyze liquidations & 1m DB coverage
    finalist_bundles: list[dict[str, Any]] = []
    liq_results = await asyncio.gather(*(fetcher.coinalyze_liquidations(r["cand"]["symbol"]) for r in survivors))
    for row, liq in zip(survivors, liq_results):
        cand = row["cand"]
        cov_1m = symbol_minute_coverage(cand["symbol"], data_dir, now=as_of)
        items, prov, bundle_sha = _build_evidence_bundle(
            cand, row["struct"], row["book"], row["oi_hist"], row["ratios"], liq, cov_1m, as_of, stage1["meta"]
        )
        finalist_bundles.append(
            {
                "symbol": cand["symbol"],
                "base_asset": cand["base_asset"],
                "tick_size": cand["tick_size"],
                "last_price": cand.get("last_price"),
                "quote_volume_24h": cand.get("quote_volume_24h"),
                "price_change_pct_24h": cand.get("price_change_pct_24h"),
                "intraday_range_pct_24h": cand.get("intraday_range_pct_24h"),
                "hotspot_score": cand.get("hotspot_score"),
                "minute_coverage": cov_1m,
                "struct": row["struct"],
                "book": row["book"],
                "evidence_items": items,
                "provenance": [p.to_dict() for p in prov],
                "evidence_bundle_sha256": bundle_sha,
            }
        )

    return {
        "universe_stats": {
            "total_fapi_perps": stage1["total_fapi_perps"],
            "non_crypto_excluded": stage1["non_crypto_excluded"],
            "scanned_hotspots": len(hotspots),
            "finalists_count": len(finalist_bundles),
            "rejected_count": len(rejected),
        },
        "finalist_bundles": finalist_bundles,
        "rejected": rejected,
    }


def make_live_fetcher() -> LiveDiscoveryFetcher:
    env = load_provider_env_settings()
    return LiveDiscoveryFetcher(coinalyze_api_key=env.coinalyze_api_key)
