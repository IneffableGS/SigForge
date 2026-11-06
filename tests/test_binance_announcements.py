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
    assert report["new"] == 2 and len(report["errors"]) == 2  # catalogs 48 and 49 returned nothing -> errors, 161 ok
    assert sync(store, BASES, get=get)["new"] == 0  # idempotent
    now = datetime(2026, 10, 26, tzinfo=timezone.utc)
    hits = store.recent_for("OP", now=now)
    assert [h["title"] for h in hits] == ["Binance Futures Will Delist OPUSDT"]
    assert store.recent_for("OP", days=1, now=now) == []


def test_parse_ignores_other_catalogs_and_incomplete_rows():
    payload = _payload(161, [{"id": 3, "title": "x", "releaseDate": 1}, {"id": None, "title": "y", "releaseDate": 1}])
    assert [a["id"] for a in parse_articles(payload, 161)] == [3]
    assert parse_articles(payload, 48) == []


# ------------------------------------------------- exit events for the event-risk guard (CHG-2026-11-031)

RELEASE = int(datetime(2026, 10, 20, tzinfo=timezone.utc).timestamp() * 1000)


def test_exit_events_are_recognized_from_real_titles():
    from sigforge.layer1_data.sources.binance_announcements import exit_kind

    assert exit_kind("Binance Futures Will Delist PTBUSDT and MITOUSDT USDⓈ-M Perpetual Contracts (2026-10-23)") == "PERP_DELIST"
    assert exit_kind("Binance Futures Will Delist Multiple USDⓈ-M Perpetual Contracts (2026-10-05)") == "PERP_DELIST"
    assert exit_kind("Binance Will Delist EPIC, QUICK on 2026-10-28") == "SPOT_DELIST"
    assert exit_kind("Binance Will Extend the Monitoring Tag to Include BICO & CVC on 2026-10-09") == "MONITORING_TAG"
    for title in ("Binance Alpha Will Remove PTB, AA, OWL, DORA (2026-10-23)",
                  "Notice of Removal of Spot Trading Pairs - 2026-10-30",
                  "Notice of Removal of Margin Trading Pairs - 2026-10-30",
                  "Binance Margin And Loans Token Delist on 2026-10-02",
                  "Binance Will List Predict (PREDICT) with Seed Tag Applied",
                  "Binance Will Remove the Monitoring Tag from FOO",
                  "Binance Futures Will Launch USDⓈ-Margined CTUSDT Perpetual Contract (2026-10-01)"):
        assert exit_kind(title) is None, title


def test_the_monitoring_tag_catalog_is_polled():
    from sigforge.layer1_data.sources.binance_announcements import CATALOGS

    assert CATALOGS[49] == "Latest Binance News" and {48, 161} <= set(CATALOGS)


def test_exit_articles_get_the_contracts_named_in_their_body_once(tmp_path):
    from sigforge.layer1_data.sources.binance_announcements import DETAIL_URL

    by_catalog = {
        161: [{"id": 10, "code": "multi", "releaseDate": RELEASE,
               "title": "Binance Futures Will Delist Multiple USDⓈ-M Perpetual Contracts (2026-10-05)"},
              {"id": 11, "code": "pairs", "releaseDate": RELEASE, "title": "Notice of Removal of Spot Trading Pairs - 2026-10-30"}],
        49: [{"id": 12, "code": "tag", "releaseDate": RELEASE,
              "title": "Binance Will Extend the Monitoring Tag to Include BICO & CVC on 2026-10-09"}],
        48: [{"id": 13, "code": "list", "releaseDate": RELEASE, "title": "Binance Will List FOO"}]}
    details = []

    def get(url, params):
        if url == DETAIL_URL:
            details.append(params["articleCode"])
            return {"data": {"body": '{"node":"p","text":"1000000BOBUSDT, PROMPTUSDT and PUMPBTCUSDT will be settled"}'}}
        return _payload(params["catalogId"], by_catalog[params["catalogId"]])

    store = AnnouncementStore(tmp_path / "binance.db")
    report = sync(store, BASES, get=get)
    assert sorted(details) == ["multi", "tag"] and report["details"] == 2  # pair removals and listings are not read
    assert store.body_symbols(10) == ["1000000BOBUSDT", "PROMPTUSDT", "PUMPBTCUSDT"]
    sync(store, BASES, get=get)
    assert sorted(details) == ["multi", "tag"]  # read once


def test_a_failed_detail_read_is_retried_on_the_next_run(tmp_path):
    from sigforge.layer1_data.sources.binance_announcements import DETAIL_URL

    art = {"id": 20, "code": "x", "releaseDate": RELEASE,
           "title": "Binance Futures Will Delist Multiple USDⓈ-M Perpetual Contracts"}
    calls = {"n": 0}

    def get(url, params):
        if url == DETAIL_URL:
            calls["n"] += 1
            if calls["n"] == 1:
                raise OSError("timeout")
            return {"data": {"body": "ABCUSDT"}}
        return _payload(params["catalogId"], [art] if params["catalogId"] == 161 else [])

    store = AnnouncementStore(tmp_path / "binance.db")
    assert sync(store, BASES, get=get)["detail_errors"]
    assert store.body_symbols(20) is None
    sync(store, BASES, get=get)
    assert store.body_symbols(20) == ["ABCUSDT"]
