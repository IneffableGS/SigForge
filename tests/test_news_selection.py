"""D2: headline selection across feeds (layer1_data.sources.news.select_news)."""

from datetime import datetime, timedelta, timezone

from sigforge.layer1_data.sources.news import mentions_asset, select_news

NOW = datetime(2026, 10, 26, 12, tzinfo=timezone.utc)


def _item(source, title, hours_ago, impact="low"):
    return {"source": source, "title": title, "impact_hint": impact,
            "published_at": (NOW - timedelta(hours=hours_ago)).isoformat()}


def test_thirteen_feeds_and_limit_ten_draw_from_ten_feeds_not_one():
    feeds = [[_item(f"feed{k}", f"story {k}-{i}", hours_ago=k + i) for i in range(10)] for k in range(13)]
    out = select_news(feeds, symbol="ETH/USDT", limit=10, now=NOW)
    assert len(out) == 10
    assert len({i["source"] for i in out}) == 10  # one each, newest feeds first


def test_recent_regulatory_items_come_first_and_old_ones_do_not():
    feeds = [[_item("coindesk", f"market {i}", hours_ago=i) for i in range(10)],
             [_item("sec", "SEC statement on crypto ETPs", hours_ago=30, impact="high")],
             [_item("fed", "FOMC statement", hours_ago=24 * 9, impact="high")]]
    out = select_news(feeds, symbol="BTC/USDT", limit=2, now=NOW)
    assert out[0]["source"] == "sec"
    assert all(i["source"] != "fed" for i in out)  # 9 days old: ranked by recency only


def test_items_naming_the_asset_rank_before_generic_ones():
    feeds = [[_item("a", "Stocks slip", 1), _item("a", "Solana ETF sees inflows", 5)],
             [_item("b", "SOL breaks out", 6), _item("b", "Gold rallies", 2)]]
    out = select_news(feeds, symbol="SOL/USDT", limit=4, now=NOW)
    assert [i["title"] for i in out[:2]] == ["Solana ETF sees inflows", "SOL breaks out"]


def test_mentions_asset_avoids_substrings():
    assert mentions_asset("ETH staking", "ETH/USDT")
    assert mentions_asset("Ether rallies", "ETH/USDT")
    assert not mentions_asset("A solution for payments", "SOL/USDT")
    assert not mentions_asset("Uniswap fees", "BTC/USDT")


def test_items_without_dates_are_kept_but_ranked_last():
    feeds = [[{"source": "x", "title": "undated", "published_at": None}], [_item("y", "dated", 1)]]
    out = select_news(feeds, symbol="BTC/USDT", limit=2, now=NOW)
    assert [i["title"] for i in out] == ["dated", "undated"]
