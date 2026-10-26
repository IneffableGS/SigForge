"""OI-36: Binance delisting / new-listing announcements as a risk-event record."""

from datetime import datetime, timezone

from sigforge.layer1_data.sources.binance_announcements import (
    AnnouncementStore,
    parse_articles,
    sync,
    universe_symbols_in,
)

BASES = ["BTC", "ETH", "OP", "SUI", "UNI", "POL"]


def _payload(catalog_id, articles):
    return {"code": "000000", "data": {"catalogs": [{"catalogId": catalog_id, "catalogName": "Delisting",
                                                     "articles": articles}]}}


def test_symbols_are_matched_as_words_or_pairs():
    assert universe_symbols_in("Binance Futures Will Delist OPUSDT and MITOUSDT Perpetual Contracts", BASES) == ["OP"]
    assert universe_symbols_in("Binance Will Delist SUI, UNI on 2026-11-01", BASES) == ["SUI", "UNI"]
    assert universe_symbols_in("Notice on OPTIMISM upgrade and UNIVERSE token", BASES) == []
    assert universe_symbols_in("Binance Alpha Will Remove PTB, AA", BASES) == []


def test_sync_stores_each_article_once_and_queries_by_symbol(tmp_path):
    release = int(datetime(2026, 10, 23, tzinfo=timezone.utc).timestamp() * 1000)
    arts = [{"id": 1, "code": "a", "title": "Binance Futures Will Delist OPUSDT", "releaseDate": release},
            {"id": 2, "code": "b", "title": "Binance Will List FOO", "releaseDate": release}]

    def get(url, params):
        return _payload(params["catalogId"], arts if params["catalogId"] == 161 else [])

    store = AnnouncementStore(tmp_path / "binance.db")
    report = sync(store, BASES, get=get)
    assert report["new"] == 2 and len(report["errors"]) == 1  # catalog 48 returned nothing -> error, 161 ok
    assert sync(store, BASES, get=get)["new"] == 0  # idempotent
    now = datetime(2026, 10, 26, tzinfo=timezone.utc)
    hits = store.recent_for("OP", now=now)
    assert [h["title"] for h in hits] == ["Binance Futures Will Delist OPUSDT"]
    assert store.recent_for("OP", days=1, now=now) == []


def test_parse_ignores_other_catalogs_and_incomplete_rows():
    payload = _payload(161, [{"id": 3, "title": "x", "releaseDate": 1}, {"id": None, "title": "y", "releaseDate": 1}])
    assert [a["id"] for a in parse_articles(payload, 161)] == [3]
    assert parse_articles(payload, 48) == []
