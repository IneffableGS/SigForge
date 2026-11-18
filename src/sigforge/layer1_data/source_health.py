"""External data-source health matrix: periodic probes, stored samples, summaries.

Every external source data layer depends on is probed with one key-free request (the
same host and path family the source uses); each probe stores whether a usable
payload came back, the HTTP status and the latency. ``summarize`` turns the
samples of a window into P50/P95 latency, availability and a status. Two local
collectors (the stream collector heartbeat and the derivatives accumulation
status) are checked by file freshness.

Sources that need an API key are probed only when their key is configured: the
key is read from the environment into memory for that one request and is never
stored, logged or returned (only status, latency and an error code are kept).
A keyed source without a key, or without a probe in the window, is ``NOT_PROBED``. A source with no probe in the window, or whose newest
probe is older than ``stale_after_s``, is ``UNKNOWN`` - never ``OK``.

Observation only: the status is not a gate and grants nothing; it is shown so
a silently failing source (403/451, a dead feed) is seen.
"""

from __future__ import annotations

import asyncio
import json
import re
import sqlite3
import statistics
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from sigforge.layer1_data.news_feed_check import _USER_AGENT as _RSS_UA
from sigforge.layer1_data.sources.farside_etf import fetch_farside_page

SCHEMA_VERSION = 1
DB_PATH = Path("source_health") / "probes.db"
PROBE_TIMEOUT_S = 15.0
PROBE_CONCURRENCY = 3
WINDOW_HOURS = 24
STALE_AFTER_S = 2 * 3600
RETENTION_DAYS = 30
OK_AVAILABILITY_PCT = 95.0
# OI-36 sync jobs write status.json with "finished_utc" and an "errors" list.
LOCAL_STALE_S = {"market_streams": 300, "derivatives_accumulation": 14 * 3600,
                 "binance_vision": 26 * 3600, "binance_announcements": 2 * 3600, "deribit_dvol": 26 * 3600,
                 "research_sources": 8 * 3600, "factor_panels_v2": 13 * 3600,
                 "single_evaluations": 26 * 3600, "crypto_index": 26 * 3600}
# Local collectors the owner retired: reported only while their status file still exists (it is
# archived with their data), so a retired collector is never an action item for being absent.
RETIRED_LOCAL = {
    # CHG-2026-11-061: per-second quotes / trades and liquidations, docs/governance/2026-11-10-market-streams-retirement.md
    "market_streams": "2026-11-10",
}

STATUS_OK = "OK"
STATUS_DEGRADED = "DEGRADED"
STATUS_DOWN = "DOWN"
STATUS_UNKNOWN = "UNKNOWN"
STATUS_NOT_PROBED = "NOT_PROBED"


@dataclass(frozen=True)
class ProbeTarget:
    source_id: str
    name: str
    category: str  # market | onchain | defi | macro | sentiment | news | flows
    url: str
    expect: str = "json"  # json | rss | html
    method: str = "GET"
    body: dict | None = None
    auth: str = "none"  # none | key_required
    # The User-Agent the real source sends, so a probe sees what the fetch sees.
    user_agent: str = "SigForge-source-health/1"
    # "farside": the page is fetched with the Farside source's own client
    # (browser TLS impersonation, OI-30) instead of the shared httpx client.
    fetcher: str = "httpx"
    # Keyed sources: which ProviderEnvSettings field holds the key and how the
    # real source sends it ("query:<param>", "header:<name>", "bearer", "apikey").
    key_field: str = ""
    key_in: str = ""
    params: tuple[tuple[str, str], ...] = ()
    # JSON field that must hold this value for the answer to count (Etherscan
    # answers 200 with status "0" for an invalid key).
    ok_field: tuple[str, str] | None = None

    @property
    def probed(self) -> bool:
        return self.auth == "none"

    def request_parts(self, key: str) -> tuple[dict[str, str], dict[str, str]]:
        """(params, headers) with the key placed the way the real source sends it."""
        params, headers = dict(self.params), {"User-Agent": self.user_agent}
        kind, _, name = self.key_in.partition(":")
        if kind == "query":
            params[name] = key
        elif kind == "header":
            headers[name] = key
        elif kind == "bearer":
            headers["Authorization"] = f"Bearer {key}"
        elif kind == "apikey":
            headers["Authorization"] = f"Apikey {key}"
        return params, headers


# Key-free endpoints of the sources registered in layer1_data/sources.
_PUBLIC_TARGETS: tuple[ProbeTarget, ...] = (
    ProbeTarget("binance_futures", "Binance USDT-M REST", "market", "https://fapi.binance.com/fapi/v1/ping"),
    ProbeTarget("binance_spot", "Binance spot REST", "market", "https://api.binance.com/api/v3/ping"),
    ProbeTarget("binance_spot_data", "Binance spot data API", "market", "https://data-api.binance.vision/api/v3/ping"),
    ProbeTarget("gateio", "Gate.io REST", "market", "https://api.gateio.ws/api/v4/spot/time"),
    ProbeTarget(
        "hyperliquid", "Hyperliquid info API", "market", "https://api.hyperliquid.xyz/info",
        method="POST", body={"type": "meta"},
    ),
    ProbeTarget("coingecko", "CoinGecko", "market", "https://api.coingecko.com/api/v3/ping"),
    ProbeTarget("alternative_me", "Fear & Greed (alternative.me)", "sentiment", "https://api.alternative.me/fng/?limit=1"),
    ProbeTarget("defillama", "DefiLlama chains", "defi", "https://api.llama.fi/v2/chains"),
    ProbeTarget("mempool", "mempool.space", "onchain", "https://mempool.space/api/v1/fees/recommended"),
    ProbeTarget(
        "blockchain_info", "blockchain.info charts", "onchain",
        "https://api.blockchain.info/charts/n-unique-addresses?timespan=2days&format=json",
    ),
    ProbeTarget("frankfurter", "Frankfurter FX", "macro", "https://api.frankfurter.app/latest"),
    ProbeTarget(
        "farside_btc", "Farside BTC ETF flows", "flows", "https://farside.co.uk/btc/", expect="html",
        fetcher="farside",
    ),
)

# Same endpoint families and key placement as the real sources; one cheap read each.
_KEYED_TARGETS: tuple[ProbeTarget, ...] = (
    ProbeTarget("fred", "FRED", "macro", "https://api.stlouisfed.org/fred/series/observations",
                auth="key_required", key_field="fred_api_key", key_in="query:api_key",
                params=(("series_id", "DGS10"), ("file_type", "json"), ("sort_order", "desc"), ("limit", "1"))),
    ProbeTarget("santiment", "Santiment", "onchain", "https://api.santiment.net/graphql", method="POST",
                body={"query": "{ currentUser { id } }"}, auth="key_required", key_field="santiment_api_key",
                key_in="apikey"),
    ProbeTarget("coinalyze", "Coinalyze", "flows", "https://api.coinalyze.net/v1/exchanges",
                auth="key_required", key_field="coinalyze_api_key", key_in="header:api_key"),
    ProbeTarget("etherscan", "Etherscan", "onchain", "https://api.etherscan.io/v2/api", auth="key_required",
                key_field="etherscan_api_key", key_in="query:apikey",
                params=(("chainid", "1"), ("module", "gastracker"), ("action", "gasoracle")),
                ok_field=("status", "1")),
    ProbeTarget("cryptoquant", "CryptoQuant", "onchain", "https://api.cryptoquant.com/v1/btc/exchange-flows/netflow",
                auth="key_required", key_field="cryptoquant_api_key", key_in="bearer",
                params=(("exchange", "all_exchange"), ("window", "day"), ("limit", "1"))),
    ProbeTarget("lunarcrush", "LunarCrush", "social", "https://lunarcrush.com/api4/public/coins/list/v2",
                auth="key_required", key_field="lunarcrush_api_key", key_in="bearer", params=(("limit", "1"),)),
    ProbeTarget("arkham", "Arkham", "onchain", "https://api.arkm.com/intelligence/entity/binance",
                auth="key_required", key_field="arkham_api_key", key_in="header:API-Key"),
    ProbeTarget(
        "cryptopanic", "CryptoPanic", "news", "https://cryptopanic.com/api/developer/v2/posts/",
        auth="key_required", key_field="cryptopanic_api_key", key_in="query:auth_token",
        params=(("public", "true"),),
    ),
)


def news_targets(feeds: Iterable[str]) -> list[ProbeTarget]:
    targets = []
    for url in feeds:
        host = urlparse(url).netloc.removeprefix("www.")
        if host:
            targets.append(ProbeTarget(f"rss:{host}", host, "news", url, expect="rss", user_agent=_RSS_UA))
    return targets


def configured_targets(targets: Sequence[ProbeTarget], settings: Any) -> list[ProbeTarget]:
    """Drop keyed targets whose provider the configuration does not use.

    2026-10-26 (HG-FIX-1026E, production authorization): CryptoQuant was removed from the on-chain
    providers but still probed (403 every time), so the health task exited 2
    permanently and a real failure would not have stood out.
    """
    dp = settings.data_providers
    in_use = {
        "fred": bool(dp.fred_enabled),
        "santiment": bool(dp.santiment.enabled),
        "coinalyze": bool(dp.liquidation_feed.enabled and dp.liquidation_feed.coinalyze_enabled),
        "etherscan": "etherscan" in dp.onchain.providers,
        "cryptoquant": "cryptoquant" in dp.onchain.providers,
        "cryptopanic": bool(settings.social.cryptopanic_enabled),
    }
    return [t for t in targets if in_use.get(t.source_id, True)]


def default_targets(news_feeds: Iterable[str] = ()) -> list[ProbeTarget]:
    return [*_PUBLIC_TARGETS, *news_targets(news_feeds), *_KEYED_TARGETS]


def _usable(expect: str, status: int, text: str, ok_field: tuple[str, str] | None = None) -> tuple[bool, str | None]:
    if not 200 <= status < 300:
        return False, f"http_{status}"
    if expect == "json":
        try:
            payload = json.loads(text)
        except ValueError:
            return False, "invalid_json"
        if ok_field is not None:
            name, wanted = ok_field
            if not isinstance(payload, dict) or str(payload.get(name)) != wanted:
                return False, f"{name}_not_{wanted}"
    elif expect == "rss":
        head = text[:4096].lower()
        if "<rss" not in head and "<feed" not in head and "<rdf" not in head:
            return False, "not_a_feed"
    elif not text.strip():
        return False, "empty_body"
    return True, None


async def probe_one(
    client: httpx.AsyncClient,
    target: ProbeTarget,
    *,
    key: str = "",
    retries: int = 0,
) -> dict[str, Any]:
    """One request. A key is placed only in this request; the stored result holds
    the status, latency and an error code, never the URL, headers or error text."""
    started = time.perf_counter()
    status: int | None = None
    params, headers = target.request_parts(key) if key else (dict(target.params), {"User-Agent": target.user_agent})
    attempts = max(1, 1 + retries)
    for attempt in range(attempts):
        try:
            if target.fetcher == "farside":
                status, text = await asyncio.to_thread(fetch_farside_page, target.url, timeout=PROBE_TIMEOUT_S)
                ok, error = _usable(target.expect, status, text)
                return _result(target, started, ok, status, error)
            if target.method == "POST":
                resp = await client.post(target.url, json=target.body or {}, headers=headers, params=params or None)
            else:
                resp = await client.get(target.url, headers=headers, params=params or None)
            status = resp.status_code
            ok, error = _usable(target.expect, status, resp.text, target.ok_field)
            return _result(target, started, ok, status, error)
        except httpx.TransportError as exc:
            if attempt + 1 < attempts:
                await asyncio.sleep(0.5 * (attempt + 1))
                continue
            return _result(target, started, False, status, type(exc).__name__)
        except httpx.HTTPError as exc:
            return _result(target, started, False, status, type(exc).__name__)
        except Exception as exc:  # noqa: BLE001 - curl_cffi errors are not httpx errors
            if target.fetcher == "httpx":
                raise
            if attempt + 1 < attempts:
                await asyncio.sleep(0.5 * (attempt + 1))
                continue
            return _result(target, started, False, status, type(exc).__name__)
    return _result(target, started, False, status, "UnknownProbeError")


def _result(target: ProbeTarget, started: float, ok: bool, status: int | None, error: str | None) -> dict[str, Any]:
    latency_ms = (time.perf_counter() - started) * 1000
    return {
        "source_id": target.source_id,
        "probed_at": datetime.now(timezone.utc).isoformat(),
        "ok": ok,
        "http_status": status,
        "latency_ms": round(latency_ms, 1),
        "error": error,
    }


async def probe_targets(
    targets: Sequence[ProbeTarget],
    *,
    client: httpx.AsyncClient | None = None,
    concurrency: int = PROBE_CONCURRENCY,
    keys: dict[str, str] | None = None,
    retries: int | None = None,
) -> list[dict[str, Any]]:
    """Probe every key-free target, and every keyed target whose key is in ``keys``
    (ProviderEnvSettings field -> value, held in memory only)."""
    from sigforge.layer1_data.http_client import market_data_http_client

    keys = {k: v.strip() for k, v in (keys or {}).items() if v and v.strip()}
    probed = [t for t in targets if t.probed or keys.get(t.key_field)]
    gate = asyncio.Semaphore(concurrency)
    effective_retries = (0 if client is not None else 2) if retries is None else retries

    async def _run(c: httpx.AsyncClient, target: ProbeTarget) -> dict[str, Any]:
        async with gate:
            return await probe_one(c, target, key=keys.get(target.key_field, ""), retries=effective_retries)

    if client is not None:
        return list(await asyncio.gather(*(_run(client, t) for t in probed)))
    async with market_data_http_client(timeout=PROBE_TIMEOUT_S) as own:
        own.follow_redirects = True
        return list(await asyncio.gather(*(_run(own, t) for t in probed)))


_SCHEMA = """
CREATE TABLE IF NOT EXISTS probes (
    source_id TEXT NOT NULL,
    probed_at TEXT NOT NULL,
    ok INTEGER NOT NULL,
    http_status INTEGER,
    latency_ms REAL,
    error TEXT
);
CREATE INDEX IF NOT EXISTS probes_source_time ON probes (source_id, probed_at);
CREATE TABLE IF NOT EXISTS observations (
    source_id TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    ok INTEGER NOT NULL,
    latency_ms REAL,
    error TEXT
);
CREATE INDEX IF NOT EXISTS observations_source_time ON observations (source_id, observed_at);
"""


class SourceHealthStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.path))
        conn.executescript(_SCHEMA)
        return conn

    def append(self, samples: Iterable[dict[str, Any]]) -> int:
        rows = [
            (s["source_id"], s["probed_at"], int(bool(s["ok"])), s.get("http_status"),
             s.get("latency_ms"), s.get("error"))
            for s in samples
        ]
        with self._connect() as conn:
            conn.executemany("INSERT INTO probes VALUES (?, ?, ?, ?, ?, ?)", rows)
        return len(rows)

    def observe(self, source_id: str, *, ok: bool, latency_ms: float | None, error: str | None,
                at: datetime | None = None) -> None:
        stamp = (at or datetime.now(timezone.utc)).isoformat()
        with self._connect() as conn:
            conn.execute("INSERT INTO observations VALUES (?, ?, ?, ?, ?)",
                         (source_id, stamp, int(bool(ok)), latency_ms, error))

    def observed_since(self, since: datetime) -> list[dict[str, Any]]:
        if not self.path.is_file():
            return []
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM observations WHERE observed_at >= ? ORDER BY observed_at",
                (since.isoformat(),),
            ).fetchall()
        return [dict(r) for r in rows]

    def prune(self, *, now: datetime, retention_days: int = RETENTION_DAYS) -> int:
        cutoff = (now - timedelta(days=retention_days)).isoformat()
        with self._connect() as conn:
            removed = conn.execute("DELETE FROM probes WHERE probed_at < ?", (cutoff,)).rowcount
            removed += conn.execute("DELETE FROM observations WHERE observed_at < ?", (cutoff,)).rowcount
            return removed

    def since(self, since: datetime) -> list[dict[str, Any]]:
        if not self.path.is_file():
            return []
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM probes WHERE probed_at >= ? ORDER BY probed_at",
                (since.isoformat(),),
            ).fetchall()
        return [dict(r) for r in rows]


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    if len(values) == 1:
        return values[0]
    return statistics.quantiles(values, n=100, method="inclusive")[int(pct) - 1]


def _status(samples: list[dict[str, Any]], *, now: datetime, stale_after_s: float) -> tuple[str, str | None]:
    if not samples:
        return STATUS_UNKNOWN, "no probe in window"
    newest = datetime.fromisoformat(samples[-1]["probed_at"])
    if (now - newest).total_seconds() > stale_after_s:
        return STATUS_UNKNOWN, "newest probe is stale"
    oks = sum(1 for s in samples if s["ok"])
    if oks == 0:
        return STATUS_DOWN, None
    if not samples[-1]["ok"] or oks * 100.0 / len(samples) < OK_AVAILABILITY_PCT:
        return STATUS_DEGRADED, None
    return STATUS_OK, None


def summarize(
    targets: Sequence[ProbeTarget],
    samples: Iterable[dict[str, Any]],
    *,
    now: datetime,
    stale_after_s: float = STALE_AFTER_S,
) -> list[dict[str, Any]]:
    by_source: dict[str, list[dict[str, Any]]] = {}
    for sample in samples:
        by_source.setdefault(sample["source_id"], []).append(sample)
    rows = []
    for target in targets:
        base = {
            "source_id": target.source_id,
            "name": target.name,
            "category": target.category,
            "auth": target.auth,
            "host": urlparse(target.url).netloc,
        }
        if not target.probed and not by_source.get(target.source_id):
            via = OBSERVED_VIA.get(target.source_id)
            rows.append({**base, "status": STATUS_NOT_PROBED,
                         "reason": "API key not configured (or not probed in the window)"
                                   + (f"; real fetches observed via {via}" if via else ""),
                         "observed_via": via,
                         "samples": 0, "availability_pct": None, "p50_ms": None, "p95_ms": None,
                         "last_probed_at": None, "last_ok_at": None, "last_error": None})
            continue
        own = sorted(by_source.get(target.source_id, []), key=lambda s: s["probed_at"])
        status, reason = _status(own, now=now, stale_after_s=stale_after_s)
        ok_latency = sorted(float(s["latency_ms"]) for s in own if s["ok"] and s["latency_ms"] is not None)
        last_ok = next((s["probed_at"] for s in reversed(own) if s["ok"]), None)
        last_error = next((s["error"] for s in reversed(own) if not s["ok"]), None)
        rows.append({
            **base,
            "status": status,
            "reason": reason,
            "samples": len(own),
            "availability_pct": round(sum(1 for s in own if s["ok"]) * 100.0 / len(own), 1) if own else None,
            "p50_ms": _round(_percentile(ok_latency, 50)),
            "p95_ms": _round(_percentile(ok_latency, 95)),
            "last_probed_at": own[-1]["probed_at"] if own else None,
            "last_ok_at": last_ok,
            "last_error": last_error,
        })
    return rows


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 1)


_FAILING = (STATUS_DEGRADED, STATUS_DOWN)
# Local rows whose failures are also notified (HG-EVOLVE-1103 D3): the factor panels
# back preregistered units. Other local collectors stay visible in the UI only.
ALERTING_LOCAL = ("factor_panels_v2", "crypto_index")


def status_transitions(previous: dict[str, Any] | None, current: dict[str, Any]) -> list[dict[str, Any]]:
    """Probed sources (and ``ALERTING_LOCAL`` local rows) whose status entered or left DEGRADED / DOWN.

    UNKNOWN and NOT_PROBED never count as a recovery or a failure: a source that
    simply was not probed has not recovered.
    """
    def alerting(report: dict[str, Any] | None) -> list[dict[str, Any]]:
        report = report or {}
        local = [r for r in report.get("local", []) if r["source_id"] in ALERTING_LOCAL]
        return [*report.get("sources", []), *local]

    before = {r["source_id"]: r["status"] for r in alerting(previous)}
    out = []
    for row in alerting(current):
        old, new = before.get(row["source_id"]), row["status"]
        if old is None or old == new:
            continue
        if new in _FAILING or (old in _FAILING and new == STATUS_OK):
            out.append({
                "source_id": row["source_id"], "name": row["name"], "category": row["category"],
                "from": old, "to": new, "last_error": row.get("last_error") or row.get("detail"),
                "availability_pct": row.get("availability_pct"),
                "at": current.get("generated_at"),
            })
    return out


# --- passive observations (real fetches through MarketDataHub) -----------------

_URL_QUERY = re.compile(r"(https?://[^\s'\"?]+)\?[^\s'\"]*")
_SECRET_PARAM = re.compile(r"(?i)\b(api[_-]?key|apikey|key|token|secret|auth[_-]?token|access[_-]?key)=[^\s&'\"]+")

# Keyed providers live inside stacked hub sources; their failures surface there.
OBSERVED_VIA = {
    "fred": "enhanced_macro",
    "santiment": "free_onchain_stack / social_stack",
    "coinalyze": "derivatives_stack",
    "etherscan": "free_onchain_stack",
    "cryptoquant": "free_onchain_stack",
    "cryptopanic": "social_stack",
}


def redact(text: str | None) -> str | None:
    """Drop URL query strings and key=value secrets from an error message."""
    if text is None:
        return None
    return _SECRET_PARAM.sub(r"\1=<redacted>", _URL_QUERY.sub(r"\1?<redacted>", text))


class FetchObserver:
    """Observer for ``MarketDataHub.set_fetch_observer`` writing to the probe store.

    ``digest()`` is attached to each snapshot so the analysis report can say
    which external sources were failing when it was produced.
    """

    def __init__(self, data_dir: str | Path) -> None:
        self._data_dir = Path(data_dir)
        self._store = SourceHealthStore(self._data_dir / DB_PATH)

    def __call__(self, source_id: str, ok: bool, latency_ms: float | None, error: str | None) -> None:
        self._store.observe(source_id, ok=ok, latency_ms=latency_ms, error=redact(error))

    def digest(self) -> dict[str, Any] | None:
        return health_digest(self._data_dir)


def fetch_observer(data_dir: str | Path) -> FetchObserver:
    return FetchObserver(data_dir)


def health_digest(data_dir: str | Path, *, now: datetime | None = None) -> dict[str, Any] | None:
    """Compact view of the latest probe report (``latest.json``), or None if absent."""
    path = Path(data_dir) / DB_PATH.parent / "latest.json"
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
        generated = datetime.fromisoformat(str(report["generated_at"]))
    except (OSError, ValueError, KeyError):
        return None
    now = now or datetime.now(timezone.utc)
    return {
        "generated_at": generated.isoformat(),
        "stale": (now - generated).total_seconds() > STALE_AFTER_S,
        "counts": report.get("counts") or {},
        "failing": [
            {"source_id": r["source_id"], "name": r.get("name"), "status": r["status"],
             "last_error": r.get("last_error")}
            for r in report.get("sources", []) + report.get("local", [])
            if r.get("status") in _FAILING
        ],
    }


def attach_fetch_observer(hub: Any, data_dir: str | Path | None) -> None:
    if data_dir is not None and hasattr(hub, "set_fetch_observer"):
        hub.set_fetch_observer(fetch_observer(data_dir))


def summarize_observed(
    samples: Iterable[dict[str, Any]], *, now: datetime, stale_after_s: float
) -> list[dict[str, Any]]:
    by_source: dict[str, list[dict[str, Any]]] = {}
    for sample in samples:
        by_source.setdefault(sample["source_id"], []).append(sample)
    rows = []
    for source_id, own in sorted(by_source.items()):
        own.sort(key=lambda s: s["observed_at"])
        as_probes = [{**s, "probed_at": s["observed_at"]} for s in own]
        status, reason = _status(as_probes, now=now, stale_after_s=stale_after_s)
        ok_latency = sorted(float(s["latency_ms"]) for s in own if s["ok"] and s["latency_ms"] is not None)
        rows.append({
            "source_id": source_id,
            "name": source_id,
            "category": "observed",
            "status": status,
            "reason": reason,
            "samples": len(own),
            "availability_pct": round(sum(1 for s in own if s["ok"]) * 100.0 / len(own), 1),
            "p50_ms": _round(_percentile(ok_latency, 50)),
            "p95_ms": _round(_percentile(ok_latency, 95)),
            "last_probed_at": own[-1]["observed_at"],
            "last_ok_at": next((s["observed_at"] for s in reversed(own) if s["ok"]), None),
            "last_error": next((s["error"] for s in reversed(own) if not s["ok"]), None),
        })
    return rows


def stream_gap_summary(data_dir: str | Path) -> dict[str, Any] | None:
    """Totals from data/market_streams/gap_report.json (written by fill_stream_gaps.py)."""
    path = Path(data_dir) / "market_streams" / "gap_report.json"
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    symbols = report.get("symbols") or []
    coverages = [s["coverage_pct"] for s in symbols if s.get("coverage_pct") is not None]
    return {
        "generated_at": report.get("generated_at"),
        "symbols": len(symbols),
        "gaps": sum(int(s.get("gaps") or 0) for s in symbols),
        "trade_gaps_filled": sum(int(s.get("trade_gaps_filled") or 0) for s in symbols),
        "missing_minutes": round(sum(float(s.get("missing_minutes") or 0) for s in symbols), 1),
        "min_coverage_pct": min(coverages) if coverages else None,
        "longest_gap_minutes": max((float(s.get("longest_gap_minutes") or 0) for s in symbols), default=None),
        "quotes_recoverable": False,
    }


def _panel_run_problems(payload: dict[str, Any]) -> tuple[bool, str]:
    """Failed timeframes / sub-panels and stalled panels from data/panels_v2/status.json.

    The run exits 2 on a partial failure, which the scheduled-task check does not
    treat as a failure, so the problems are read from the status file itself.
    """
    failed = [tf for tf, row in (payload.get("timeframes") or {}).items() if not row.get("ok")]
    failed += [name for name in ("deriv_4h", "flow_1h") if (payload.get(name) or {}).get("error")]
    stale = [name for name, row in (payload.get("freshness") or {}).items() if row.get("stale")]
    parts = ([f"failed: {', '.join(failed)}"] if failed else []) + ([f"stale: {', '.join(stale)}"] if stale else [])
    return bool(parts), "; ".join(parts) or "all panels ok"


def local_collectors(data_dir: str | Path, *, now: datetime) -> list[dict[str, Any]]:
    """Freshness of the local collectors' own status files."""
    data_dir = Path(data_dir)
    checks = (
        ("market_streams", "Binance stream collector", data_dir / "market_streams" / "heartbeat.json", "utc"),
        ("derivatives_accumulation", "Derivatives accumulation", data_dir / "derivatives_accumulation_status.json",
         "finished_utc"),
        ("binance_vision", "Binance Data Vision sync", data_dir / "binance_vision" / "status.json", "finished_utc"),
        ("binance_announcements", "Binance announcements", data_dir / "announcements" / "status.json",
         "finished_utc"),
        ("deribit_dvol", "Deribit DVOL", data_dir / "deribit" / "status.json", "finished_utc"),
        ("research_sources", "Coin Metrics / DefiLlama / attention", data_dir / "research_sources" / "status.json",
         "finished_utc"),
        ("factor_panels_v2", "Universe v2 factor panels", data_dir / "panels_v2" / "status.json", "run_at"),
        ("single_evaluations", "Preregistered single evaluations",
         data_dir / "research" / "single_evaluations" / "status.json", "finished_utc"),
        # CHG-2026-11-013: every collector reads the index contract of the current month
        ("crypto_index", "Crypto 20 index contract", data_dir / "research" / "crypto_index" / "status.json",
         "finished_utc"),
    )
    rows = []
    for source_id, name, path, field in checks:
        if source_id in RETIRED_LOCAL and not path.exists():
            continue
        row = {"source_id": source_id, "name": name, "category": "local", "path": path.name,
               "updated_at": None, "age_s": None, "detail": None}
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            updated = datetime.fromisoformat(str(payload[field]))
        except (OSError, ValueError, KeyError, TypeError):
            rows.append({**row, "status": STATUS_UNKNOWN, "reason": "status file missing or unreadable"})
            continue
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        age = (now - updated).total_seconds()
        stale = age > LOCAL_STALE_S[source_id]
        if source_id == "market_streams":
            failed = payload.get("health") != "healthy"
            detail = payload.get("health")
        elif source_id == "factor_panels_v2":
            failed, detail = _panel_run_problems(payload)
        elif "errors" in payload:
            failed = bool(payload["errors"])
            detail = f"errors={len(payload['errors'])}"
        else:
            failed = payload.get("exit_code") != 0
            detail = f"exit_code={payload.get('exit_code')}"
        status = STATUS_UNKNOWN if stale else (STATUS_DEGRADED if failed else STATUS_OK)
        rows.append({**row, "status": status, "reason": "status file is stale" if stale else None,
                     "updated_at": updated.isoformat(), "age_s": round(age), "detail": detail})
    return rows


def health_report(
    data_dir: str | Path,
    targets: Sequence[ProbeTarget],
    *,
    now: datetime | None = None,
    window_hours: float = WINDOW_HOURS,
) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    store = SourceHealthStore(Path(data_dir) / DB_PATH)
    samples = store.since(now - timedelta(hours=window_hours))
    sources = summarize(targets, samples, now=now)
    observed = summarize_observed(
        store.observed_since(now - timedelta(hours=window_hours)), now=now,
        stale_after_s=window_hours * 3600,
    )
    counts: dict[str, int] = {}
    for row in sources:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": now.isoformat(),
        "window_hours": window_hours,
        "stale_after_s": STALE_AFTER_S,
        "newest_probe_at": samples[-1]["probed_at"] if samples else None,
        "counts": counts,
        "sources": sources,
        "observed": observed,
        "local": local_collectors(data_dir, now=now),
        "stream_gaps": stream_gap_summary(data_dir),
        "authority": "OBSERVATION_ONLY",
    }
