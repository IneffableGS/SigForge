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
from sigforge.layer1_data.sources.news import mentions_asset, regulatory_metadata_for_source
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
_CRYPTOCOMPARE_NEWS_URL = "https://min-api.cryptocompare.com/data/v2/news/?lang=EN"
_COINGECKO_TRENDING_URL = "https://api.coingecko.com/api/v3/search/trending"

# Common English words that collide with Binance Futures tickers when matched naively.
_AMBIGUOUS_ENGLISH_TICKERS = frozenset(
    {
        "PUMP", "NEAR", "ONE", "LINK", "GAS", "HOT", "ICE", "FUN", "MAGIC", "SUPER",
        "MOVE", "LINEA", "FORM", "HOME", "MEME", "CAT", "DOG", "AI", "IO", "OP",
        "ARB", "SUN", "WIN", "KEY", "BADGER", "CAKE", "BAKE", "COOKIE", "RARE",
        "HIGH", "OPEN", "ACE", "MASK", "PEOPLE", "STATUS", "SAFE", "BOND", "ORDER",
        "ACT", "PARTI", "INIT", "BANANA", "STORY", "PIXEL", "PORTAL", "CYBER",
        "BLUR", "LOOKS", "SPELL", "CORE", "ROSE", "MINT", "GOLD", "SILVER", "OIL",
        "US", "SOON", "SKY", "LIGHT", "TREE", "SIGN", "BABY", "BIO", "W",
    }
)
_EXTRA_ASSET_NAMES: dict[str, tuple[str, ...]] = {
    "PUMP": ("pump.fun", "pumpfun"),
    "HYPE": ("hyperliquid",),
    "BERA": ("berachain",),
    "WLD": ("worldcoin",),
    "ICP": ("internet computer",),
    "TAO": ("bittensor",),
    "JUP": ("jupiter",),
    "ENA": ("ethena",),
    "TIA": ("celestia",),
    "SEI": ("sei network",),
    "TON": ("toncoin",),
    "TRX": ("tron",),
    "SHIB": ("shiba inu",),
    "BONK": ("bonk",),
    "WIF": ("dogwifhat",),
    "AAVE": ("aave",),
    "RENDER": ("render network",),
    "FET": ("fetch.ai",),
    "PEPE": ("pepe",),
    "TRUMP": ("official trump", "$trump"),
}
_CRYPTO_CONTEXT_RE = re.compile(
    r"\b(token|coin|futures|perp|perpetual|binance|bybit|okx|airdrop|listing|listed|rally|surge|whale|protocol|defi|memecoin)\b",
    re.IGNORECASE,
)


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

    async def _get_json(self, url: str, params: dict[str, Any] | None = None, *, timeout: float = 12.0) -> Any:
        async with market_data_http_client(timeout=timeout) as client:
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

    async def funding_rate_hist(self, symbol: str, limit: int = 30) -> list[dict[str, Any]]:
        """Fetch historical 8h funding settlements (30 rows ~= 10d) for distribution context."""
        try:
            payload = await self._get_json(
                f"{FAPI_BASE}/fapi/v1/fundingRate",
                params={"symbol": symbol, "limit": limit},
                timeout=8.0,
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

    async def coingecko_trending(self) -> list[dict[str, Any]]:
        """Best-effort live CoinGecko top-15 trending lookup when local cache is missing/stale."""
        try:
            payload = await self._get_json(_COINGECKO_TRENDING_URL, timeout=6.0)
            coins = payload.get("coins") if isinstance(payload, dict) else None
            if not isinstance(coins, list):
                return []
            out: list[dict[str, Any]] = []
            for rank, wrap in enumerate(coins, 1):
                item = (wrap or {}).get("item") if isinstance(wrap, dict) else None
                if isinstance(item, dict) and item.get("symbol"):
                    out.append({"rank": rank, "symbol": str(item["symbol"]).upper(), "name": str(item.get("name") or "")})
            return out
        except Exception:  # noqa: BLE001
            return []

    async def live_news_headlines(self) -> list[dict[str, Any]]:
        """Best-effort live crypto headline supplement (covers mid-caps beyond the 6-coin RSS seed)."""
        try:
            payload = await self._get_json(_CRYPTOCOMPARE_NEWS_URL, timeout=6.0)
            rows = payload.get("Data") if isinstance(payload, dict) else None
            if not isinstance(rows, list):
                return []
            out: list[dict[str, Any]] = []
            for item in rows[:60]:
                if not isinstance(item, dict):
                    continue
                pub_sec = _f(item.get("published_on"))
                if not pub_sec:
                    continue
                pub_iso = datetime.fromtimestamp(pub_sec, tz=timezone.utc).isoformat()
                out.append(
                    {
                        "title": str(item.get("title") or ""),
                        "source": str(item.get("source") or "cryptocompare"),
                        "published_at": pub_iso,
                        "categories": str(item.get("categories") or ""),
                    }
                )
            return out
        except Exception:  # noqa: BLE001
            return []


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
    """Read PIT smart & whale cohort positioning from ``hyperliquid/positioning.db`` <= as_of with 7d baseline."""
    db_path = data_dir / "hyperliquid" / "positioning.db"
    if not db_path.is_file():
        return {}, {"status": "UNAVAILABLE", "reason": "positioning.db missing"}
    as_of_iso = as_of.isoformat()
    since_24h = (as_of - timedelta(hours=24)).isoformat()
    since_7d = (as_of - timedelta(days=7)).isoformat()
    hist_series: dict[tuple[str, str], list[float]] = {}
    snapshots_7d = 0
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

            snap_count_row = conn.execute(
                "SELECT COUNT(*) FROM snapshots WHERE snapshot_at <= ? AND snapshot_at >= ?",
                (latest_ts, since_7d),
            ).fetchone()
            snapshots_7d = int((snap_count_row or (0,))[0] or 0)
            for cohort, coin, long_n, short_n, net_n in conn.execute(
                "SELECT cohort, coin, long_notional, short_notional, net_notional "
                "FROM cohort_positioning WHERE snapshot_at <= ? AND snapshot_at >= ?",
                (latest_ts, since_7d),
            ).fetchall():
                gross_h = float(long_n or 0.0) + float(short_n or 0.0)
                if gross_h > 0:
                    hist_series.setdefault((str(cohort), str(coin).upper()), []).append(float(net_n or 0.0) / gross_h)
    except sqlite3.Error as exc:
        return {}, {"status": "UNAVAILABLE", "reason": str(exc)}

    out: dict[str, dict[str, Any]] = {}
    for cohort, coin, long_n, short_n, net_n, n_long, n_short, w_lev in cur_rows:
        sym = str(coin).upper()
        slot = out.setdefault(sym, {"snapshot_at": latest_ts, "prev_snapshot_at": prev_ts, "snapshots_7d": snapshots_7d})
        long_v, short_v, net_v = float(long_n or 0.0), float(short_n or 0.0), float(net_n or 0.0)
        gross = long_v + short_v
        net_ratio = round(net_v / gross, 4) if gross > 0 else 0.0
        prev_net = prev_map.get((str(cohort), sym))
        series = hist_series.get((str(cohort), sym), [])
        mean_7d = round(sum(series) / len(series), 4) if series else None
        pct_7d = (
            round(100.0 * sum(1 for v in series if v <= net_ratio) / len(series), 1)
            if len(series) >= 3
            else None
        )
        slot[str(cohort)] = {
            "long_notional": long_v,
            "short_notional": short_v,
            "net_notional": net_v,
            "net_ratio": net_ratio,
            "net_shift_24h_usd": round(net_v - prev_net, 2) if prev_net is not None else None,
            "n_long": int(n_long or 0),
            "n_short": int(n_short or 0),
            "weighted_leverage": _f(w_lev),
            "samples_7d": len(series),
            "mean_7d_ratio": mean_7d,
            "pct_rank_7d": pct_7d,
        }

    lag_sec = max(0.0, (as_of - datetime.fromisoformat(latest_ts.replace("Z", "+00:00"))).total_seconds())
    return out, {
        "status": "FULL" if lag_sec <= 7200 else "STALE",
        "snapshot_at": latest_ts,
        "lag_sec": round(lag_sec, 1),
        "snapshots_7d": snapshots_7d,
    }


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
    if not title or len(base_asset) < 2:
        return False
    base = base_asset.upper()
    if re.search(rf"(?:\${re.escape(base)}\b|\b{re.escape(symbol)}\b|\b{re.escape(base)}/USDT\b)", title, re.IGNORECASE):
        return True
    lower = title.lower()
    if any(re.search(rf"\b{re.escape(alias)}\b", lower) for alias in _EXTRA_ASSET_NAMES.get(base, ())):
        return True
    if base in _AMBIGUOUS_ENGLISH_TICKERS:
        if not title.isupper() and re.search(rf"\b{re.escape(base)}\b", title) and _CRYPTO_CONTEXT_RE.search(title):
            return True
        return False
    return mentions_asset(title, symbol)


def _load_news_and_attention(
    data_dir: Path,
    as_of: datetime,
    active_bases: dict[str, str],  # symbol -> base_asset
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Load local point-in-time news archive (<= as_of) + CoinGecko trending + Wiki views."""
    per_sym: dict[str, dict[str, Any]] = {}
    meta: dict[str, Any] = {
        "news_status": "UNAVAILABLE",
        "trending_status": "UNAVAILABLE",
        "wiki_status": "UNAVAILABLE",
        "news_rows_72h": 0,
        "news_rows_24h": 0,
        "macro_headlines_72h": 0,
        "macro_headlines_24h": 0,
        "news_sources": [],
    }
    as_of_iso = as_of.isoformat()
    since_72h_iso = (as_of - timedelta(hours=72)).isoformat()
    since_24h_iso = (as_of - timedelta(hours=24)).isoformat()

    news_db = data_dir / "news_archive.db"
    if news_db.is_file():
        try:
            with sqlite3.connect(f"file:{news_db.as_posix()}?mode=ro", uri=True) as conn:
                rows = conn.execute(
                    "SELECT symbol, title, source, published_at, archived_at FROM news_archive "
                    "WHERE archived_at <= ? AND COALESCE(published_at, archived_at) >= ? ORDER BY id DESC LIMIT 600",
                    (as_of_iso, since_72h_iso),
                ).fetchall()
            latest_news_at = max((str(r[3] or r[4] or "") for r in rows), default=None)
            meta["news_status"] = "FULL" if rows else "PARTIAL"
            meta["news_fetched_at"] = latest_news_at
            seen_headlines: set[tuple[str, str]] = set()
            src_set: set[str] = set()
            for _, title, source, pub_at, arch_at in rows:
                title_str = str(title or "").strip()
                pub_str = str(pub_at or arch_at or "")
                dedup_key = (title_str.lower(), pub_str[:16])
                if not title_str or dedup_key in seen_headlines:
                    continue
                seen_headlines.add(dedup_key)
                is_24h = pub_str >= since_24h_iso
                meta["news_rows_72h"] += 1
                if is_24h:
                    meta["news_rows_24h"] += 1
                src_str = str(source or "")
                if src_str:
                    src_set.add(src_str.split("/")[2] if "://" in src_str else src_str)
                reg_meta = regulatory_metadata_for_source(src_str)
                if reg_meta["impact_hint"] in ("high", "medium"):
                    meta["macro_headlines_72h"] += 1
                    if is_24h:
                        meta["macro_headlines_24h"] += 1
                matched_syms = [
                    sym for sym, base in active_bases.items() if _match_symbol_in_title(title_str, sym, base)
                ]
                for sym in matched_syms:
                    slot = per_sym.setdefault(sym, {"headlines_24h": 0, "headlines_72h": 0, "headlines": []})
                    slot["headlines_72h"] += 1
                    if is_24h:
                        slot["headlines_24h"] += 1
                    if len(slot["headlines"]) < 4:
                        slot["headlines"].append({"title": title_str[:140], "source": src_str, "at": pub_str})
            meta["news_sources"] = sorted(src_set)[:12]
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


async def _merge_live_attention_supplements(
    fetcher: DiscoveryFetcher,
    *,
    as_of: datetime,
    active_bases: dict[str, str],
    att_map: dict[str, dict[str, Any]],
    att_meta: dict[str, Any],
) -> None:
    """Optionally enrich att_map from live CoinGecko trending & CryptoCompare news within PIT <= as_of."""
    want_cg = callable(getattr(fetcher, "coingecko_trending", None))
    want_news = callable(getattr(fetcher, "live_news_headlines", None))
    if not (want_cg or want_news):
        return

    async def _noop() -> list[dict[str, Any]]:
        return []

    cg_coro = fetcher.coingecko_trending() if want_cg else _noop()  # type: ignore[attr-defined]
    news_coro = fetcher.live_news_headlines() if want_news else _noop()  # type: ignore[attr-defined]
    cg_rows, live_news = await asyncio.gather(cg_coro, news_coro)

    if cg_rows:
        att_meta["trending_status"] = "FULL"
        att_meta["trending_at"] = att_meta.get("trending_at") or as_of.isoformat()
        att_meta["trending_live_supplement"] = True
        for row in cg_rows:
            b = str(row.get("symbol") or "").upper()
            rank = int(row.get("rank") or 0)
            if not b or rank <= 0:
                continue
            for sym, base in active_bases.items():
                if base == b:
                    slot = att_map.setdefault(sym, {"headlines_24h": 0, "headlines_72h": 0, "headlines": []})
                    slot["trending_rank"] = min(int(slot.get("trending_rank") or rank), rank)

    if live_news:
        as_of_iso = as_of.isoformat()
        since_72h_iso = (as_of - timedelta(hours=72)).isoformat()
        since_24h_iso = (as_of - timedelta(hours=24)).isoformat()
        seen = {
            (h["title"].lower(), h["at"][:16])
            for s in att_map.values()
            for h in (s.get("headlines") or [])
        }
        for item in live_news:
            title_str = str(item.get("title") or "").strip()
            pub_str = str(item.get("published_at") or "")
            if not title_str or not pub_str or pub_str > as_of_iso or pub_str < since_72h_iso:
                continue
            dkey = (title_str.lower(), pub_str[:16])
            if dkey in seen:
                continue
            seen.add(dkey)
            is_24h = pub_str >= since_24h_iso
            src_str = str(item.get("source") or "cryptocompare")
            matched = [sym for sym, base in active_bases.items() if _match_symbol_in_title(title_str, sym, base)]
            for sym in matched:
                slot = att_map.setdefault(sym, {"headlines_24h": 0, "headlines_72h": 0, "headlines": []})
                slot["headlines_72h"] += 1
                if is_24h:
                    slot["headlines_24h"] += 1
                if len(slot["headlines"]) < 4:
                    slot["headlines"].append({"title": title_str[:140], "source": src_str, "at": pub_str})
        att_meta["news_live_supplement_rows"] = len(live_news)
        att_meta["news_status"] = "FULL"
        if not att_meta.get("news_fetched_at"):
            att_meta["news_fetched_at"] = as_of_iso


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
    await _merge_live_attention_supplements(
        fetcher, as_of=as_of, active_bases=active_bases, att_map=att_map, att_meta=att_meta
    )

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
    r_trades = _percentile_ranks([float(r["trade_count_24h"]) for r in raw_rows])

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
        row["rank_trade_count_pct"] = r_trades[i]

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
    valid_mask = np.isfinite(atr_arr) & (s1h.close > 0)
    valid_atr = atr_arr[valid_mask]
    valid_atr_pct = (atr_arr[valid_mask] / s1h.close[valid_mask] * 100.0) if np.any(valid_mask) else np.array([], dtype=np.float64)
    cur_atr = float(valid_atr[-1]) if len(valid_atr) else 0.0
    cur_close = float(s1h.close[-1])
    atr_pct_1h = (cur_atr / cur_close * 100.0) if cur_close > 0 else 0.0
    med_atr = float(np.median(valid_atr[-72:])) if len(valid_atr) >= 14 else cur_atr
    atr_expansion = (cur_atr / med_atr) if med_atr > 0 else 1.0
    if len(valid_atr_pct) >= 12:
        atr_5d_p25, atr_5d_p50, atr_5d_p75 = [round(float(x), 3) for x in np.percentile(valid_atr_pct, [25, 50, 75])]
        atr_5d_pct_rank = round(float(np.mean(valid_atr_pct <= atr_pct_1h) * 100.0), 1)
    else:
        atr_5d_p25 = atr_5d_p50 = atr_5d_p75 = round(atr_pct_1h, 3)
        atr_5d_pct_rank = 50.0

    dmi_res = dmi(s1h.high, s1h.low, s1h.close, di_length=14, adx_smoothing=14)
    adx_val = float(dmi_res.adx[-1]) if len(dmi_res.adx) and np.isfinite(dmi_res.adx[-1]) else None
    plus_di = float(dmi_res.plus_di[-1]) if len(dmi_res.plus_di) and np.isfinite(dmi_res.plus_di[-1]) else None
    minus_di = float(dmi_res.minus_di[-1]) if len(dmi_res.minus_di) and np.isfinite(dmi_res.minus_di[-1]) else None

    ema20_1h = ema(s1h.close, 20)
    ema50_1h = ema(s1h.close, 50)
    rsi1h = rsi(s1h.close, 14)
    macd1h = macd(s1h.close, 12, 26, 9)
    bb1h = bb(s1h.close, 20, 2.0)

    # Spike/manipulation check: tail wicks vs true candle body over last 24 1h bars & 5d baseline
    all_rng = np.maximum(s1h.high - s1h.low, 1e-12)
    all_body = np.abs(s1h.close - s1h.open)
    all_wick = (all_rng - all_body) / all_rng
    wick_ratio_24h = float(np.mean(all_wick[-24:]))
    wick_5d_median = round(float(np.median(all_wick)), 3)
    wick_5d_p75 = round(float(np.percentile(all_wick, 75)), 3)

    # Divergences on 15m & 1h (causal confirmed divergences inside recent bars + alignment analysis)
    recent_divs: list[str] = []
    div_details: list[dict[str, Any]] = []
    for tf_name, ind_name, ser, ind_arr, lookback in (
        ("1h", "MACD", s1h, macd1h.histogram, 18),
        ("1h", "RSI", s1h, rsi1h, 18),
    ):
        for side in ("bullish", "bearish"):
            evs = detect_divergences(ser.high, ser.low, ind_arr, side=side, left=3, right=3)
            fresh = [e for e in evs if e.confirmed_index >= len(ser.close) - lookback]
            if fresh:
                recent_divs.append(f"{tf_name} {ind_name} {side}({len(fresh)})")
                div_details.append(
                    {
                        "tf": tf_name,
                        "indicator": ind_name,
                        "side": side,
                        "count": len(fresh),
                        "bars_ago": len(ser.close) - 1 - max(e.confirmed_index for e in fresh),
                    }
                )
    if len(s15m.close) >= 50:
        macd15 = macd(s15m.close, 12, 26, 9)
        for side in ("bullish", "bearish"):
            evs = detect_divergences(s15m.high, s15m.low, macd15.histogram, side=side, left=3, right=3)
            fresh15 = [e for e in evs if e.confirmed_index >= len(s15m.close) - 24]
            if fresh15:
                recent_divs.append(f"15m MACD {side}")
                div_details.append(
                    {
                        "tf": "15m",
                        "indicator": "MACD",
                        "side": side,
                        "count": len(fresh15),
                        "bars_ago": len(s15m.close) - 1 - max(e.confirmed_index for e in fresh15),
                    }
                )

    sides_1h = {d["side"] for d in div_details if d["tf"] == "1h"}
    sides_15m = {d["side"] for d in div_details if d["tf"] == "15m"}
    all_sides = sides_1h | sides_15m
    if not div_details:
        div_alignment = "none"
    elif sides_1h and sides_15m and (sides_1h != sides_15m or len(all_sides) > 1):
        div_alignment = "cross_tf_conflict"
    elif len(all_sides) > 1:
        div_alignment = "mixed_conflict"
    elif len(div_details) >= 2:
        div_alignment = f"aligned_{next(iter(all_sides))}"
    else:
        div_alignment = f"single_{next(iter(all_sides))}"

    # Volume ping on 1m bars & volume continuity on 1h/1m
    bars_1m_models: list[OHLCVBar] = []
    vol_1m_vals: list[float] = []
    for r in k1m_raw:
        if len(r) >= 6:
            vol_1m_vals.append(float(r[5]))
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
    vol_1h_p10 = float(np.percentile(s1h.volume, 10)) if len(s1h.volume) else 0.0
    vol_1h_p50 = float(np.median(s1h.volume)) if len(s1h.volume) else 0.0
    vol_1h_p10_p50_ratio = round(vol_1h_p10 / vol_1h_p50, 3) if vol_1h_p50 > 0 else None
    zero_vol_1m_pct = round(100.0 * sum(1 for v in vol_1m_vals if v <= 0) / len(vol_1m_vals), 1) if vol_1m_vals else None

    return {
        "bars_1h": n1h,
        "bars_15m": len(s15m.close),
        "bars_1m": len(vol_1m_vals),
        "latest_lag_sec": round(latest_lag_sec, 1),
        "gap_ratio_1h": round(gap_ratio, 4),
        "atr_pct_1h": round(atr_pct_1h, 3),
        "atr_expansion_ratio": round(atr_expansion, 3),
        "atr_5d_p25": atr_5d_p25,
        "atr_5d_p50": atr_5d_p50,
        "atr_5d_p75": atr_5d_p75,
        "atr_5d_pct_rank": atr_5d_pct_rank,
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
        "wick_5d_median": wick_5d_median,
        "wick_5d_p75": wick_5d_p75,
        "recent_divergences": recent_divs,
        "divergence_details": div_details,
        "divergence_alignment": div_alignment,
        "volume_surge_ratio_24h": round(vol_surge_24h, 2),
        "vol_1h_p10_p50_ratio": vol_1h_p10_p50_ratio,
        "zero_vol_1m_pct": zero_vol_1m_pct,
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


def _classify_oi_regime(
    oi_chg_pct: float | None,
    ret_24h_pct: float | None,
    taker_ratio: float | None,
    funding_bps: float,
) -> tuple[str, str, str]:
    """Four-quadrant OI attribution (OI delta alone cannot distinguish new longs from new shorts)."""
    if oi_chg_pct is None:
        return "unknown", "缺少OI序列", "未获取到24h OI时序"
    ret = float(ret_24h_pct or 0.0)
    if oi_chg_pct >= 2.0 and ret >= 0.0:
        if taker_ratio is not None and taker_ratio < 0.92:
            return "long_buildup_divergent", "增仓上行(Taker偏卖)", "OI上升且价格涨，但Taker主动卖出占优，需防被动吸筹或逼空尾声"
        return "long_buildup", "新多建仓主导", "OI与价格同涨" + ("且主动买盘/正费率配合" if (taker_ratio or 1.0) >= 1.0 or funding_bps >= 0 else "")
    if oi_chg_pct >= 2.0 and ret < 0.0:
        return "short_buildup", "新增空头/套保抛压主导", "OI上升但24h价格下跌，表明增量合约由主动做空或向下套保驱动"
    if oi_chg_pct <= -2.0 and ret >= 0.0:
        return "short_covering", "空头回补去杠杆", "OI回落叠加价格反弹，主因为空头平仓止损而非新多趋势追涨"
    if oi_chg_pct <= -2.0 and ret < 0.0:
        return "long_unwinding", "多头止损去杠杆", "OI与价格同步下行，主因为多头平仓减仓"
    return "balanced_turnover", "存量换手平稳", "OI 24h 净变动小于 ±2%，以多空存量对倒为主"


def _summarize_funding_hist(f_hist: list[dict[str, Any]], cur_funding_bps: float) -> dict[str, Any]:
    rates_bps: list[float] = []
    for r in f_hist or []:
        val = _f((r or {}).get("fundingRate")) if isinstance(r, dict) else None
        if val is not None:
            rates_bps.append(round(val * 10_000.0, 2))
    if not rates_bps:
        return {"samples": 0}
    arr = np.array(rates_bps, dtype=np.float64)
    pct_rank = round(float(np.mean(arr <= cur_funding_bps) * 100.0), 1)
    return {
        "samples": len(rates_bps),
        "min_bps": round(float(np.min(arr)), 2),
        "p25_bps": round(float(np.percentile(arr, 25)), 2),
        "median_bps": round(float(np.median(arr)), 2),
        "p75_bps": round(float(np.percentile(arr, 75)), 2),
        "max_bps": round(float(np.max(arr)), 2),
        "pct_rank": pct_rank,
    }


def _summarize_depth_samples(samples: list[dict[str, Any]]) -> dict[str, Any]:
    """Merge initial + stability check orderbook metrics cleanly."""
    if not samples:
        return {"spread_bps": None, "depth_10_usdt": 0.0, "est_slippage_10k_bps": None, "depth_samples_count": 0}
    base = dict(samples[0])
    depths = [float(s.get("depth_10_usdt") or 0.0) for s in samples]
    spreads = [float(s["spread_bps"]) for s in samples if s.get("spread_bps") is not None]
    slips = [float(s["est_slippage_10k_bps"]) for s in samples if s.get("est_slippage_10k_bps") is not None]
    mean_d = sum(depths) / len(depths) if depths else 0.0
    cv_pct = round(float(np.std(depths) / mean_d * 100.0), 2) if (len(depths) >= 2 and mean_d > 0) else None
    base["depth_samples_count"] = len(samples)
    base["worst_depth_10_usdt"] = round(min(depths), 2) if depths else 0.0
    base["worst_spread_bps"] = round(max(spreads), 2) if spreads else base.get("spread_bps")
    base["worst_est_slippage_10k_bps"] = round(max(slips), 2) if slips else base.get("est_slippage_10k_bps")
    base["depth_cv_pct"] = cv_pct
    return base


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
    funding_hist: list[dict[str, Any]] | None = None,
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
    att_meta = meta.get("att") or {}
    add(
        "catalyst",
        "24h 量能异动",
        f"24h 成交额 {cand['quote_volume_24h'] / 1e6:.1f}M USDT（较72h基线 {struct['volume_surge_ratio_24h']:.2f}x），1m 买盘脉冲 {struct['volume_ping_count']} 次（{struct['volume_ping_alert']}）",
        "binance_fapi+volume_ping",
        {"vol_surge": struct["volume_surge_ratio_24h"], "pings": struct["volume_ping_count"]},
        lag=lag_1h,
        polarity="support" if struct["volume_surge_ratio_24h"] >= 1.3 or struct["volume_ping_count"] >= 2 else "neutral",
    )
    h24 = int(att.get("headlines_24h") or 0)
    h72 = int(att.get("headlines_72h") or 0)
    t_rank = att.get("trending_rank")
    w_ratio = att.get("wiki_surge_ratio")
    rank_trades = float(cand.get("rank_trade_count_pct") or 0.0)
    rank_qv = float(cand.get("rank_quote_vol_pct") or 0.0)
    trades_24h = int(cand.get("trade_count_24h") or 0)
    timeliness_note = (
        "（仅24~72h旧闻、近24h无新增直指催化）"
        if (h72 > 0 and h24 == 0)
        else ("（近24h有直指新闻催化）" if h24 > 0 else "（主流RSS未直接提及该标的，按盘面成交活跃度与全市场分位评估）")
    )
    macro_24 = int(att_meta.get("macro_headlines_24h") or 0)
    news_rows_72 = int(att_meta.get("news_rows_72h") or 0)
    news_status = str(att_meta.get("news_status") or "UNAVAILABLE")
    news_at = str(att_meta.get("news_fetched_at") or att_meta.get("trending_at") or as_of_iso)
    add(
        "catalyst",
        "新闻舆情与全市场注意力",
        (
            f"标的直指新闻 24h={h24}条/72h={h72}条{timeliness_note}；外部新闻库[{news_status}, 72h去重共{news_rows_72}条, 宏观监管24h={macro_24}条]；"
            f"CoinGecko热搜={f'#{t_rank}' if t_rank else '未入前15'}，Wiki={w_ratio or '无'}；"
            f"全市场注意力 P{rank_trades:.0f} 分位（24h成交 {trades_24h:,} 笔，成交额 P{rank_qv:.0f} 分位）"
        ),
        "news_archive+free_sources+binance_fapi",
        {
            "headlines_24h": h24,
            "headlines_72h": h72,
            "headlines": att.get("headlines") or [],
            "timeliness_note": timeliness_note,
            "macro_headlines_24h": macro_24,
            "news_db_status": news_status,
            "news_rows_72h": news_rows_72,
            "news_fetched_at": att_meta.get("news_fetched_at"),
            "trending_rank": t_rank,
            "wiki_surge_ratio": w_ratio,
            "trade_count_24h": trades_24h,
            "rank_trade_count_pct": rank_trades,
            "rank_quote_vol_pct": rank_qv,
        },
        fetched=news_at,
        polarity="support" if (t_rank or h24 > 0 or (w_ratio or 0) >= 1.3 or rank_trades >= 80.0) else "neutral",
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
    atr_exp = float(struct["atr_expansion_ratio"])
    atr_dir_label = "扩张" if atr_exp >= 1.15 else ("收敛" if atr_exp <= 0.85 else "平稳")
    add(
        "structure",
        "多周期波动率与历史分位",
        (
            f"1h ATR 占比 {struct['atr_pct_1h']:.2f}%（相对72h中位数{atr_dir_label} {atr_exp:.2f}x；"
            f"5日分布 P25/P50/P75={struct.get('atr_5d_p25', struct['atr_pct_1h']):.2f}%/"
            f"{struct.get('atr_5d_p50', struct['atr_pct_1h']):.2f}%/{struct.get('atr_5d_p75', struct['atr_pct_1h']):.2f}%，"
            f"当前位于5日第 {struct.get('atr_5d_pct_rank', 50.0):.0f} 分位），24h振幅 {cand['intraday_range_pct_24h']:.2f}%"
        ),
        "binance_futures_ohlcv",
        {
            "atr_pct": struct["atr_pct_1h"],
            "atr_expansion": atr_exp,
            "atr_regime": atr_dir_label,
            "atr_5d_p25": struct.get("atr_5d_p25"),
            "atr_5d_p50": struct.get("atr_5d_p50"),
            "atr_5d_p75": struct.get("atr_5d_p75"),
            "atr_5d_pct_rank": struct.get("atr_5d_pct_rank"),
            "range_24h": cand["intraday_range_pct_24h"],
        },
        lag=lag_1h,
        polarity="support" if atr_exp >= 1.15 else "neutral",
    )
    adx = struct.get("adx_14_1h")
    add(
        "structure",
        "趋势与动能结构",
        f"ADX(14)={adx if adx is not None else '--'}，EMA20{'>' if struct.get('ema20_gt_ema50_1h') else '<='}EMA50，1h RSI={struct.get('rsi_14_1h')}",
        "binance_futures_ohlcv",
        {"adx": adx, "ema20_gt_50": struct.get("ema20_gt_ema50_1h"), "rsi_1h": struct.get("rsi_14_1h"), "bb_bandwidth": struct.get("bb_bandwidth_1h")},
        lag=lag_1h,
        polarity="support" if adx is not None and adx >= 22 else "neutral",
    )
    if struct.get("recent_divergences"):
        align = str(struct.get("divergence_alignment") or "none")
        align_note = (
            " [跨周期方向冲突：大周期与15m出现反向背离，可能为大级别中的次级反抽/回踩，需人工判定主方向]"
            if align in ("cross_tf_conflict", "mixed_conflict")
            else (" [多周期/多指标同向共振]" if align.startswith("aligned_") else "")
        )
        add(
            "structure",
            "因果价格/指标背离信号",
            f"近期触发因果背离: {', '.join(struct['recent_divergences'])}{align_note}",
            "indicators.detect_divergences",
            {
                "signals": struct["recent_divergences"],
                "alignment": align,
                "details": struct.get("divergence_details") or [],
            },
            lag=lag_1h,
            polarity="neutral" if "conflict" in align else "support",
        )

    # --- DERIVATIVES DOMAIN ---
    oi_chg_24h_pct = None
    if len(oi_hist) >= 2:
        first_oi = _f(oi_hist[0].get("sumOpenInterestValue")) or _f(oi_hist[0].get("sumOpenInterest"))
        last_oi = _f(oi_hist[-1].get("sumOpenInterestValue")) or _f(oi_hist[-1].get("sumOpenInterest"))
        if first_oi and first_oi > 0 and last_oi is not None:
            oi_chg_24h_pct = round((last_oi - first_oi) / first_oi * 100.0, 2)
    funding_bps = round(float(cand.get("funding_rate") or 0.0) * 10_000.0, 2)
    f_dist = _summarize_funding_hist(funding_hist or [], funding_bps)
    taker_ratio = _f(deriv_ratios.get("taker_buy_sell_ratio"))
    taker_24h = _f(deriv_ratios.get("taker_buy_sell_ratio_24h_mean"))
    top_ls = _f(deriv_ratios.get("top_trader_long_short_ratio"))
    top_ls_24h = _f(deriv_ratios.get("top_trader_long_short_ratio_24h_mean"))
    top_pos_ls = _f(deriv_ratios.get("top_trader_position_long_short_ratio"))
    top_pos_24h = _f(deriv_ratios.get("top_trader_position_long_short_ratio_24h_mean"))
    global_ls = _f(deriv_ratios.get("long_short_ratio"))
    global_ls_24h = _f(deriv_ratios.get("long_short_ratio_24h_mean"))
    sample_hours = int(deriv_ratios.get("sample_hours") or 1)
    oi_regime, oi_label, oi_reason = _classify_oi_regime(
        oi_chg_24h_pct, cand.get("price_change_pct_24h"), taker_ratio, funding_bps
    )
    f_dist_txt = (
        f"（10日P25/中位/P75={f_dist['p25_bps']:+.2f}/{f_dist['median_bps']:+.2f}/{f_dist['p75_bps']:+.2f} bps，当前第{f_dist['pct_rank']:.0f}分位）"
        if f_dist.get("samples", 0) >= 3
        else "（暂无历史费率分布样本）"
    )
    add(
        "derivatives",
        "持仓量四象限归因与资金费率分布",
        (
            f"24h OI变化 {oi_chg_24h_pct if oi_chg_24h_pct is not None else '--'}% → [{oi_label}] {oi_reason}；"
            f"当期有符号费率 {funding_bps:+.2f} bps{f_dist_txt}"
        ),
        "binance_fapi+premiumIndex+fundingRate",
        {
            "oi_chg_24h_pct": oi_chg_24h_pct,
            "oi_regime": oi_regime,
            "oi_attribution": oi_reason,
            "funding_bps": funding_bps,
            "funding_10d": f_dist,
        },
        polarity="support" if oi_chg_24h_pct is not None and abs(oi_chg_24h_pct) >= 5.0 else "neutral",
    )
    ls_div_notes: list[str] = []
    if top_pos_ls is not None and top_ls is not None and ((top_pos_ls > 1.15 and top_ls < 0.90) or (top_pos_ls < 0.88 and top_ls > 1.12)):
        ls_div_notes.append("大户按持仓量与按账户数方向不一致（少数巨鲸重仓反向）")
    if top_pos_ls is not None and global_ls is not None and ((top_pos_ls > 1.15 and global_ls < 0.90) or (top_pos_ls < 0.88 and global_ls > 1.12)):
        ls_div_notes.append("大户持仓与全网散户账户存在结构对手盘分歧")
    elif top_ls is not None and global_ls is not None and ((top_ls > 1.15 and global_ls < 0.90) or (top_ls < 0.88 and global_ls > 1.12)):
        ls_div_notes.append("大户账户与全网散户多空方向背离")
    add(
        "derivatives",
        "多空比与主动成交失衡",
        (
            f"Taker买/卖比 {taker_ratio if taker_ratio is not None else '--'}"
            f"{f'(24h均值 {taker_24h:.2f})' if taker_24h is not None else ''}；"
            f"大户持仓量多空比 {top_pos_ls if top_pos_ls is not None else '--'} / 大户账户数多空比 {top_ls if top_ls is not None else '--'} "
            f"vs 全网账户数 {global_ls if global_ls is not None else '--'}（口径: Binance 1h×{sample_hours}h）"
            + (f"；{'，'.join(ls_div_notes)}" if ls_div_notes else "")
        ),
        "binance_derivatives",
        {
            "taker_ratio": taker_ratio,
            "taker_ratio_24h_mean": taker_24h,
            "top_pos_ls": top_pos_ls,
            "top_pos_ls_24h_mean": top_pos_24h,
            "top_ls": top_ls,
            "top_ls_24h_mean": top_ls_24h,
            "global_ls": global_ls,
            "global_ls_24h_mean": global_ls_24h,
            "sample_hours": sample_hours,
            "period": deriv_ratios.get("period") or "1h",
            "divergence_notes": ls_div_notes,
        },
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
        s_pct = (smart or {}).get("pct_rank_7d")
        s_mean7 = (smart or {}).get("mean_7d_ratio")
        s_n = f"{(smart or {}).get('n_long', 0)}多/{(smart or {}).get('n_short', 0)}空" if smart else "--"
        w_n = f"{(whale or {}).get('n_long', 0)}多/{(whale or {}).get('n_short', 0)}空" if whale else "--"
        bn_ref = top_pos_ls if top_pos_ls is not None else top_ls
        cross_consistent = True
        cross_note = "无Binance大户对照"
        if s_ratio is not None and bn_ref is not None:
            if (s_ratio < -0.15 and bn_ref > 1.25) or (s_ratio > 0.15 and bn_ref < 0.80):
                cross_consistent = False
                cross_note = f"跨所背离(Hyperliquid Smart={s_ratio:+.2f} vs Binance大户={bn_ref:.2f})"
            else:
                cross_note = f"跨所一致(Hyperliquid Smart vs Binance大户={bn_ref:.2f})"
        hist_txt = (
            f"，7日均值={s_mean7:+.2f}(第{s_pct:.0f}分位)"
            if (s_mean7 is not None and s_pct is not None)
            else "（7日历史快照样本<3，暂无分位基准）"
        )
        add(
            "onchain_whale",
            "Hyperliquid 鲸鱼与聪明钱仓位",
            (
                f"口径 net_ratio=(多-空)/(多+空)：Smart({s_n}) 净比 {s_ratio if s_ratio is not None else '--'}（24h变动 {s_shift_str}{hist_txt}）| "
                f"Whale({w_n}) 净比 {w_ratio if w_ratio is not None else '--'} | {cross_note}"
            ),
            "hyperliquid_positioning",
            {
                "smart": smart,
                "whale": whale,
                "snapshots_7d": hl.get("snapshots_7d") or meta.get("hl", {}).get("snapshots_7d"),
                "binance_top_ref": bn_ref,
                "cross_exchange_consistent": cross_consistent,
                "cross_note": cross_note,
            },
            fetched=str(hl.get("snapshot_at") or as_of_iso),
            lag=meta["hl"].get("lag_sec"),
            polarity="support" if abs(float(s_shift or 0.0)) >= 100_000 else "neutral",
        )

    # --- FEASIBILITY DOMAIN ---
    worst_depth = float(book.get("worst_depth_10_usdt") or book.get("depth_10_usdt") or 0.0)
    worst_spread = book.get("worst_spread_bps") if book.get("worst_spread_bps") is not None else book.get("spread_bps")
    cv_txt = f"，深度波动CV={book['depth_cv_pct']:.1f}%" if book.get("depth_cv_pct") is not None else ""
    vol_p10_ratio = struct.get("vol_1h_p10_p50_ratio")
    zero_1m = struct.get("zero_vol_1m_pct")
    add(
        "feasibility",
        "盘口深度与时序稳定性",
        (
            f"BBO点差 {book['spread_bps']} bps（{book.get('depth_samples_count', 1)}次采样最差 {worst_spread} bps），"
            f"前10档单边深度 ${book['depth_10_usdt']:,.0f}（最差 ${worst_depth:,.0f}{cv_txt}），"
            f"1万U滑点 {book.get('est_slippage_10k_bps') or '--'} bps；"
            f"1h量连续性P10/P50={vol_p10_ratio if vol_p10_ratio is not None else '--'}，"
            f"近1h零成交1m占比={f'{zero_1m:.1f}%' if zero_1m is not None else '--'}"
        ),
        "binance_orderbook_depth10+klines",
        {**book, "vol_1h_p10_p50_ratio": vol_p10_ratio, "zero_vol_1m_pct": zero_1m},
        polarity="support" if (book["spread_bps"] or 99) <= 5.0 and worst_depth >= 100_000 else "neutral",
    )
    tbv_txt = "含Orderflow主动买量" if minute_cov.get("has_taker_buy_volume") else "缺taker_buy_volume列"
    add(
        "feasibility",
        "1m 历史回测库与完整度校验",
        (
            f"已入库 {minute_cov['rows']:,}/{minute_cov.get('expected_bars', minute_cov['rows']):,} 根1m K线 "
            f"（{minute_cov['first']}~{minute_cov['last']}，完整度 {minute_cov.get('completeness_pct', 100.0):.1f}%，"
            f"缺口 {minute_cov.get('missing_bars', 0)} 根，SHA-256校验文件 {minute_cov.get('sha256_verified_files', 0)}/{minute_cov.get('files_count', 0)}，"
            f"剔除坏行 {minute_cov.get('malformed_dropped', 0)}，{tbv_txt}）"
            if minute_cov.get("rows", 0) > 0
            else "本地暂未预缓存1m历史（带入回测时将自动通过 Binance Data Vision SHA-256 .CHECKSUM 校验下载并补齐近尾1m与主动买量）"
        ),
        "minute_klines_db",
        minute_cov,
        polarity="support" if (not minute_cov.get("needs_hydration") and minute_cov.get("completeness_pct", 0.0) >= 95.0) else "neutral",
    )

    # --- RISK CRITIQUE DOMAIN ---
    wick = float(struct.get("wick_ratio_24h") or 0.0)
    wick_med = float(struct.get("wick_5d_median") or wick)
    wick_rubric = "阈值口径[警戒≥0.62 / 预警≥0.72 / 否决≥0.88]"
    if wick >= 0.72:
        add(
            "risk",
            "高影线插针噪音预警",
            f"近24h影线占振幅均值比例达 {wick:.1%}（5日均值基准 {wick_med:.1%}，{wick_rubric}），频繁上下插针易打穿窄止损",
            "ohlcv_microstructure",
            {"wick_ratio_24h": wick, "wick_5d_median": wick_med, "thresholds": {"warn": 0.62, "alert": 0.72, "veto": 0.88}},
            polarity="objection",
        )
    if abs(funding_bps) >= 6.0:
        add(
            "risk",
            "资金费率拥挤挤压风险",
            f"当期有符号费率 {funding_bps:+.2f} bps（绝对值≥6.0 bps；{f_dist_txt}，存在{'多头过热踩踏' if funding_bps > 0 else '空头逼空'}风险）",
            "binance_premiumIndex+fundingRate",
            {"funding_bps": funding_bps, "funding_10d": f_dist},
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
            (
                f"24h 影线噪比 {wick:.2f}（5日均值 {wick_med:.2f}，{wick_rubric}），"
                f"1h ATR={struct['atr_pct_1h']:.2f}%（5日第{struct.get('atr_5d_pct_rank', 50.0):.0f}分位），"
                f"当期费率 {funding_bps:+.2f} bps{f_dist_txt}，合约上线 {cand.get('onboard_days', 0):.0f} 天"
            ),
            "binance_futures_ohlcv+premiumIndex+fundingRate",
            {
                "wick_ratio_24h": wick,
                "wick_5d_median": wick_med,
                "atr_pct_1h": struct["atr_pct_1h"],
                "atr_5d_pct_rank": struct.get("atr_5d_pct_rank"),
                "funding_bps": funding_bps,
                "funding_10d": f_dist,
            },
            lag=lag_1h,
            polarity="neutral",
        )

    provenance = [
        SourceProvenance("binance_fapi_24hr", "catalyst+feasibility", "FULL", as_of_iso, 0.0, "全市场实时Ticker、成交笔数与深度多点稳定度"),
        SourceProvenance("binance_futures_ohlcv", "structure", "FULL" if (lag_1h or 0) <= 3600 else "STALE", as_of_iso, lag_1h, f"1h={struct['bars_1h']}根 / 15m={struct['bars_15m']}根（含5日分位与背离一致性）"),
        SourceProvenance(
            "binance_derivatives",
            "derivatives",
            "FULL" if taker_ratio is not None else "PARTIAL",
            as_of_iso,
            0.0,
            f"Binance 1h×{sample_hours}h 大户持仓量/账户数多空比、散户比、Taker均值与10日费率分布",
        ),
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
            "Hyperliquid Smart/Whale 队列仓位(含7日历史分位与跨所验证)" if (smart or whale) else "该币种未在 Hyperliquid 跟踪列或库不可用",
        ),
        SourceProvenance(
            "news_archive+free_sources",
            "catalyst",
            "FULL" if (att.get("headlines_72h") or att.get("trending_rank") or att_meta.get("news_status") == "FULL") else "PARTIAL",
            str(att_meta.get("news_fetched_at") or att_meta.get("trending_at") or ""),
            None,
            f"标的直指72h新闻={h72}条(24h={h24}条), 库内总新闻={news_rows_72}条, trending={t_rank or '无'}",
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

    # Enrich surviving finalists with rate-limited Coinalyze liquidations, 10d funding distribution,
    # 3-sample short-interval depth stability & 1m DB coverage integrity
    is_live = isinstance(fetcher, LiveDiscoveryFetcher)

    async def enrich_survivor(row: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
        sym = row["cand"]["symbol"]
        px = row["cand"].get("last_price")
        liq = await fetcher.coinalyze_liquidations(sym)
        f_hist_fn = getattr(fetcher, "funding_rate_hist", None)
        f_hist = await f_hist_fn(sym, limit=30) if callable(f_hist_fn) else []
        samples = [row["book"]]
        for _ in range(2):
            if is_live:
                await asyncio.sleep(0.35)
            try:
                b_next = await fetcher.depth(sym, 10)
                samples.append(_compute_orderbook_metrics(b_next, px))
            except Exception:  # noqa: BLE001
                break
        return liq, f_hist if isinstance(f_hist, list) else [], _summarize_depth_samples(samples)

    enrichments = await asyncio.gather(*(enrich_survivor(r) for r in survivors))
    finalist_bundles: list[dict[str, Any]] = []
    for row, (liq, f_hist, stable_book) in zip(survivors, enrichments):
        cand = row["cand"]
        cov_1m = symbol_minute_coverage(cand["symbol"], data_dir, now=as_of)
        items, prov, bundle_sha = _build_evidence_bundle(
            cand,
            row["struct"],
            stable_book,
            row["oi_hist"],
            row["ratios"],
            liq,
            cov_1m,
            as_of,
            stage1["meta"],
            funding_hist=f_hist,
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
                "book": stable_book,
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
