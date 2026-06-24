from __future__ import annotations

from unittest.mock import MagicMock, patch

from sigforge.layer1_data.news_feed_check import probe_news_feeds


def test_probe_news_feeds_empty_config():
    report = probe_news_feeds([])
    assert report["ok"] is False
    assert report["configured"] == 0
    assert "news_feeds 为空" in (report.get("error") or "")


def test_probe_news_feeds_missing_feedparser():
    with patch("sigforge.layer1_data.news_feed_check._feedparser_available", return_value=False):
        report = probe_news_feeds(["https://example.com/feed.xml"])
    assert report["ok"] is False
    assert report["feedparser_installed"] is False
    assert "feedparser" in (report.get("error") or "")


def test_probe_news_feeds_success():
    entry = MagicMock()
    entry.title = "Bitcoin rises on ETF flows"

    parsed_ok = MagicMock()
    parsed_ok.status = 200
    parsed_ok.bozo = False
    parsed_ok.entries = [entry, entry]

    parsed_fail = MagicMock()
    parsed_fail.status = 404
    parsed_fail.bozo = False
    parsed_fail.entries = []

    with patch("sigforge.layer1_data.news_feed_check._feedparser_available", return_value=True):
        with patch(
            "sigforge.layer1_data.news_feed_check.fetch_parsed_feed",
            side_effect=[parsed_ok, parsed_fail],
        ):
            report = probe_news_feeds(
                ["https://good.example/feed", "https://bad.example/feed"],
            )

    assert report["ok"] is True
    assert report["ok_count"] == 1
    assert report["fail_count"] == 1
    assert report["feeds"][0]["ok"] is True
    assert report["feeds"][0]["entries"] == 2
    assert "Bitcoin" in (report["feeds"][0]["sample_title"] or "")


def test_probe_news_feeds_all_fail():
    parsed = MagicMock()
    parsed.status = 200
    parsed.bozo = True
    parsed.bozo_exception = ValueError("invalid xml")
    parsed.entries = []

    with patch("sigforge.layer1_data.news_feed_check._feedparser_available", return_value=True):
        with patch("sigforge.layer1_data.news_feed_check.fetch_parsed_feed", return_value=parsed):
            report = probe_news_feeds(["https://broken.example/feed"])

    assert report["ok"] is False
    assert report["fail_count"] == 1
