"""Free research sources replacing Santiment's lagged free tier (OI-33 follow-up). Data only.

All verified 2026-10-26 without a key; nothing here feeds a live decision.

* Coin Metrics Community API (community-api.coinmetrics.io): daily BTC / ETH
  exchange inflow / outflow (USD), exchange supply, MVRV, active addresses,
  transactions. A day is published the next day ~02:00 UTC with status
  ``flash`` and may be revised: every fetched value is stored with its status,
  and a changed value is logged in ``revisions`` (history revision tracking).
* DefiLlama (free endpoints): total stablecoin circulating supply, DEX volume
  and protocol fees, daily history. Unlock and bridge endpoints are Pro (402).
* Attention: English Wikipedia daily page views of each asset's article
  (Wikimedia REST, official) and the CoinGecko trending-search ranks.
  Assets without a dedicated article (NEAR, OP, ARB) are left out rather
  than mapped to a generic page.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

COINMETRICS_URL = "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"
COINMETRICS_ASSETS = ("btc", "eth")
COINMETRICS_METRICS = ("FlowInExUSD", "FlowOutExUSD", "SplyExNtv", "CapMVRVCur", "AdrActCnt", "TxCnt")
STABLECOINS_URL = "https://stablecoins.llama.fi/stablecoincharts/all"
DEX_URL = "https://api.llama.fi/overview/dexs"
FEES_URL = "https://api.llama.fi/overview/fees"
PAGEVIEWS_URL = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/{title}/daily/{start}/{end}"
TRENDING_URL = "https://api.coingecko.com/api/v3/search/trending"
# Canonical article titles checked against the page-view API (redirect titles count ~0 views).
WIKI_ARTICLES = {
    "BTC": "Bitcoin", "ETH": "Ethereum", "SOL": "Solana_(blockchain_platform)",
    "BNB": "BNB_Smart_Chain_(blockchain_platform)", "XRP": "XRP_Ledger", "ADA": "Cardano_(blockchain_platform)",
    "DOGE": "Dogecoin", "AVAX": "Avalanche_(blockchain_platform)", "DOT": "Polkadot_(blockchain_platform)",
    "LINK": "Chainlink_(blockchain_oracle)", "LTC": "Litecoin", "BCH": "Bitcoin_Cash", "UNI": "Uniswap",
    "POL": "Polygon_(blockchain)", "SUI": "Sui_(blockchain_platform)", "ATOM": "Cosmos_(network)",
    "APT": "Aptos_Labs",
}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS coinmetrics (
    asset TEXT NOT NULL, day TEXT NOT NULL, metric TEXT NOT NULL, value REAL, status TEXT,
    fetched_at TEXT NOT NULL, PRIMARY KEY (asset, day, metric)
);
CREATE TABLE IF NOT EXISTS revisions (
    source TEXT NOT NULL, key TEXT NOT NULL, old_value REAL, new_value REAL, old_status TEXT,
    new_status TEXT, revised_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS defillama_daily (
    series TEXT NOT NULL, day TEXT NOT NULL, value REAL NOT NULL, PRIMARY KEY (series, day)
);
CREATE TABLE IF NOT EXISTS wiki_pageviews (
    asset TEXT NOT NULL, day TEXT NOT NULL, article TEXT NOT NULL, views INTEGER NOT NULL,
    PRIMARY KEY (asset, day)
);
CREATE TABLE IF NOT EXISTS coingecko_trending (
    snapshot_at TEXT NOT NULL, rank INTEGER NOT NULL, symbol TEXT NOT NULL, coin_id TEXT,
    PRIMARY KEY (snapshot_at, rank)
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _day(ts: datetime) -> str:
    return ts.date().isoformat()


class ResearchSourceStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as conn:
            conn.executescript(_SCHEMA)

    def upsert_coinmetrics(self, rows: Iterable[tuple[str, str, str, float | None, str | None]]) -> dict[str, int]:
        """Insert or update; a changed value or status is logged in ``revisions``."""
        stats = {"new": 0, "revised": 0}
        now = _now()
        with sqlite3.connect(self.path) as conn:
            for asset, day, metric, value, status in rows:
                old = conn.execute("SELECT value, status FROM coinmetrics WHERE asset=? AND day=? AND metric=?",
                                   (asset, day, metric)).fetchone()
                if old is None:
                    stats["new"] += 1
                elif old[0] != value or old[1] != status:
                    stats["revised"] += 1
                    conn.execute("INSERT INTO revisions VALUES ('coinmetrics', ?, ?, ?, ?, ?, ?)",
                                 (f"{asset}/{day}/{metric}", old[0], value, old[1], status, now))
                else:
                    continue
                conn.execute("INSERT OR REPLACE INTO coinmetrics VALUES (?, ?, ?, ?, ?, ?)",
                             (asset, day, metric, value, status, now))
        return stats

    def upsert(self, table: str, rows: list[tuple]) -> int:
        width = {"defillama_daily": 3, "wiki_pageviews": 4, "coingecko_trending": 4}[table]
        with sqlite3.connect(self.path) as conn:
            conn.executemany(f"INSERT OR REPLACE INTO {table} VALUES ({','.join('?' * width)})", rows)
        return len(rows)


def parse_coinmetrics(payload: dict) -> list[tuple[str, str, str, float | None, str | None]]:
    out = []
    for row in payload.get("data") or []:
        day = str(row["time"])[:10]
        for metric in COINMETRICS_METRICS:
            if metric not in row:
                continue
            try:
                value = float(row[metric])
            except (TypeError, ValueError):
                value = None
            out.append((row["asset"], day, metric, value, row.get(f"{metric}-status")))
    return out


def sync_coinmetrics(store: ResearchSourceStore, get: Callable[[str, dict], dict], *, days: int) -> dict[str, Any]:
    start = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
    params = {"assets": ",".join(COINMETRICS_ASSETS), "metrics": ",".join(COINMETRICS_METRICS),
              "frequency": "1d", "start_time": start, "page_size": 10000}
    rows: list = []
    payload = get(COINMETRICS_URL, params)
    rows += parse_coinmetrics(payload)
    while payload.get("next_page_url"):
        payload = get(payload["next_page_url"], {})
        rows += parse_coinmetrics(payload)
    return {"rows": len(rows), **store.upsert_coinmetrics(rows)}


def sync_defillama(store: ResearchSourceStore, get: Callable[[str, dict], Any]) -> dict[str, Any]:
    """Daily history; today's still-accumulating point is dropped (it would be revised)."""
    rows = []
    for point in get(STABLECOINS_URL, {}):
        usd = (point.get("totalCirculatingUSD") or {}).get("peggedUSD")
        if usd is not None:
            rows.append(("stablecoin_supply_usd", _day(datetime.fromtimestamp(int(point["date"]), timezone.utc)), float(usd)))
    for series, url in (("dex_volume_usd", DEX_URL), ("fees_usd", FEES_URL)):
        payload = get(url, {"excludeTotalDataChartBreakdown": "true"})
        for ts, value in payload.get("totalDataChart") or []:
            rows.append((series, _day(datetime.fromtimestamp(int(ts), timezone.utc)), float(value)))
    today = datetime.now(timezone.utc).date().isoformat()
    return {"rows": store.upsert("defillama_daily", [r for r in rows if r[1] < today])}


def sync_attention(store: ResearchSourceStore, get: Callable[[str, dict], Any], *, days: int,
                   bases: Iterable[str] | None = None) -> dict[str, Any]:
    end = datetime.now(timezone.utc).date() - timedelta(days=1)
    start = end - timedelta(days=days)
    rows, errors = [], []
    for base, article in WIKI_ARTICLES.items():
        if bases is not None and base not in bases:
            continue
        url = PAGEVIEWS_URL.format(title=quote(article, safe=""), start=start.strftime("%Y%m%d00"),
                                   end=end.strftime("%Y%m%d00"))
        try:
            for item in get(url, {}).get("items") or []:
                d = date(int(item["timestamp"][:4]), int(item["timestamp"][4:6]), int(item["timestamp"][6:8]))
                rows.append((base, d.isoformat(), article, int(item["views"])))
        except Exception as exc:  # noqa: BLE001 - one article failing must not stop the rest
            errors.append(f"wiki {base}: {type(exc).__name__}: {exc}"[:200])
    snap = _now()
    trending = [(snap, i + 1, str(c["item"].get("symbol", "")).upper(), c["item"].get("id"))
                for i, c in enumerate(get(TRENDING_URL, {}).get("coins") or [])]
    return {"wiki_rows": store.upsert("wiki_pageviews", rows), "trending": store.upsert("coingecko_trending", trending),
            "errors": errors}
