"""Free research sources: Coin Metrics revisions, DefiLlama partial day, attention parsing."""

import sqlite3
from datetime import datetime, timedelta, timezone

from sigforge.layer1_data.sources import research_free_sources as rfs


def _cm(value, status="flash"):
    return {"data": [{"asset": "btc", "time": "2026-10-24T00:00:00.000000000Z", "FlowInExUSD": value,
                      "FlowInExUSD-status": status, "AdrActCnt": "100"}]}


def test_coinmetrics_revisions_are_logged(tmp_path):
    store = rfs.ResearchSourceStore(tmp_path / "s.db")
    get = lambda url, params: _cm("10.5")  # noqa: E731
    assert rfs.sync_coinmetrics(store, get, days=5) == {"rows": 2, "new": 2, "revised": 0}
    assert rfs.sync_coinmetrics(store, get, days=5)["revised"] == 0  # unchanged
    out = rfs.sync_coinmetrics(store, lambda url, params: _cm("11.0", "reviewed"), days=5)
    assert out["revised"] == 1
    with sqlite3.connect(store.path) as conn:
        rev = conn.execute("SELECT key, old_value, new_value, old_status, new_status FROM revisions").fetchall()
        assert rev == [("btc/2026-10-24/FlowInExUSD", 10.5, 11.0, "flash", "reviewed")]


def test_defillama_drops_the_still_open_day(tmp_path):
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    yday = today - timedelta(days=1)

    def get(url, params):
        if url == rfs.STABLECOINS_URL:
            return [{"date": str(int(yday.timestamp())), "totalCirculatingUSD": {"peggedUSD": 3e11}},
                    {"date": str(int(today.timestamp())), "totalCirculatingUSD": {"peggedUSD": 3.01e11}}]
        return {"totalDataChart": [[int(yday.timestamp()), 5e9], [int(today.timestamp()), 1e9]]}

    store = rfs.ResearchSourceStore(tmp_path / "s.db")
    assert rfs.sync_defillama(store, get) == {"rows": 3}
    with sqlite3.connect(store.path) as conn:
        days = {r[0] for r in conn.execute("SELECT day FROM defillama_daily")}
    assert days == {yday.date().isoformat()}


def test_attention_reads_pageviews_and_trending(tmp_path):
    def get(url, params):
        if url == rfs.TRENDING_URL:
            return {"coins": [{"item": {"symbol": "btc", "id": "bitcoin"}}, {"item": {"symbol": "pepe", "id": "pepe"}}]}
        assert "Bitcoin" in url
        return {"items": [{"timestamp": "2026102400", "views": 2300}, {"timestamp": "2026102500", "views": 2200}]}

    store = rfs.ResearchSourceStore(tmp_path / "s.db")
    out = rfs.sync_attention(store, get, days=2, bases=["BTC"])
    assert out == {"wiki_rows": 2, "trending": 2, "errors": []}
    with sqlite3.connect(store.path) as conn:
        assert conn.execute("SELECT rank, symbol FROM coingecko_trending ORDER BY rank").fetchall() == [(1, "BTC"), (2, "PEPE")]
