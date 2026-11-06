"""Notification event journal (owner 2026-11-05: alerts page, CHG-2026-11-021): every event the dispatcher
evaluates is recorded with its priority and outcome, delivered or suppressed. 2026-11-05 showed why: an
unmapped alert state fell to P3 and nobody could see it."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sigforge.notifications.daily_report import daily_report_event, experimental_alert_event
from sigforge.notifications.dispatcher import NotificationDispatcher
from sigforge.notifications.event import NotificationEvent

NOW = datetime(2026, 11, 9, 0, 45, tzinfo=timezone.utc)


class OkChannel:
    name = "email"

    def __init__(self):
        self.sent = []

    def send(self, event, decision):  # the adapter result shape of EmailChannelAdapter.send
        self.sent.append(event.event_id)
        return {"ok": True, "channel": self.name}


def _dispatcher(tmp_path, channel):
    return NotificationDispatcher.for_data_dir(tmp_path, channels={channel.name: channel}, now=lambda: NOW)


def _journal(tmp_path):
    path = tmp_path / "notifications" / "events.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def test_a_delivered_alert_is_recorded_with_its_priority_and_title(tmp_path):
    channel = OkChannel()
    event = experimental_alert_event("mainnet", "stopped", title="止损触发", body="累计 -30.10 USDT",
                                     evidence_ref="experimental_live/mainnet/ledger.jsonl", observed_at=NOW)
    _dispatcher(tmp_path, channel).dispatch(event, channel="email")
    row = _journal(tmp_path)[-1]
    assert (row["event_type"], row["state"], row["human_priority"], row["delivered"]) == (
        "experimental_live.alert", "stopped", "P0", True)
    assert "止损触发" in row["title"] and row["body"] == "累计 -30.10 USDT" and row["suppressed"] is None


def test_a_suppressed_event_is_recorded_too(tmp_path):
    channel = OkChannel()
    event = NotificationEvent(event_type="experimental_live.alert", entity="experimental_live", entity_id="demo",
                              state="some_unmapped_state", source="scheduled", observed_at_utc=NOW,
                              evidence_ref="x", payload={"title": "t", "body": "b"})
    _dispatcher(tmp_path, channel).dispatch(event, channel="email")
    row = _journal(tmp_path)[-1]
    assert row["human_priority"] == "P3" and row["delivered"] is False and row["suppressed"].startswith("policy:")
    assert channel.sent == []


def test_the_daily_report_html_is_not_copied_and_long_bodies_are_cut(tmp_path):
    channel = OkChannel()
    event = daily_report_event("2026-11-09", subject="[SigForge 日报]", text="x" * 5000, html="<html>big</html>",
                               evidence_ref="notifications/reports/2026-11-09.html", observed_at=NOW)
    _dispatcher(tmp_path, channel).dispatch(event, channel="email")
    row = _journal(tmp_path)[-1]
    assert "<html>big</html>" not in json.dumps(row) and "html" not in row and len(row["body"]) <= 2001


def test_a_dispatcher_without_a_journal_writes_none(tmp_path):
    from sigforge.notifications.dedup import NotificationDedupStore
    from sigforge.notifications.delivery import DeliveryLedger

    channel = OkChannel()
    dispatcher = NotificationDispatcher(ledger=DeliveryLedger(tmp_path / "ledger.jsonl"),
                                        dedup=NotificationDedupStore(tmp_path / "dedup.json"),
                                        channels={"email": channel}, now=lambda: NOW)
    dispatcher.dispatch(experimental_alert_event("demo", "stopped", title="t", body="b", evidence_ref="x",
                                                 observed_at=NOW), channel="email")
    assert not (tmp_path / "notifications").exists()
