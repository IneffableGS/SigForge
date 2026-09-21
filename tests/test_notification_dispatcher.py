"""M-03 dispatcher (single egress) and M-05 Feishu adapter."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from sigforge.notifications.adapters.feishu import FeishuChannelAdapter, build_event_card
from sigforge.notifications.dedup import NotificationDedupStore
from sigforge.notifications.delivery import DeliveryConfig, DeliveryLedger
from sigforge.notifications.dispatcher import NotificationDispatcher
from sigforge.notifications.event import NotificationEvent
from sigforge.notifications.feishu_app import FeishuAppClient
from sigforge.notifications.policy import P2, P3, NotificationPolicy

T0 = datetime(2026, 9, 21, 3, 0, tzinfo=timezone.utc)


def _event(state: str = "open_long", *, source="runtime") -> NotificationEvent:
    return NotificationEvent(
        event_type="alert.signal",
        entity="symbol",
        entity_id="BTCUSDT",
        state=state,
        source=source,
        observed_at_utc=T0,
        evidence_ref="trace:abc",
    )


class FakeChannel:
    name = "feishu"

    def __init__(self, *results) -> None:
        self.sent: list[NotificationEvent] = []
        self._results = list(results) or [{"ok": True}]

    def send(self, event: NotificationEvent, decision) -> dict:
        self.sent.append(event)
        index = min(len(self.sent) - 1, len(self._results) - 1)
        return self._results[index]


class FakeFeishuClient:
    def __init__(self, *, configured=True, result=None) -> None:
        self.configured = configured
        self.cards: list[dict] = []
        self._result = result or {"ok": True, "channel": "feishu_app", "response": {"code": 0}}

    def send_interactive_card(self, card: dict) -> dict:
        self.cards.append(card)
        return dict(self._result)


def _decision(event: NotificationEvent):
    return NotificationPolicy().evaluate(event)


def _dispatcher(tmp_path, channel) -> tuple[NotificationDispatcher, DeliveryLedger, NotificationDedupStore]:
    base = tmp_path / "notifications"
    ledger = DeliveryLedger(base / "delivery_ledger.jsonl")
    dedup = NotificationDedupStore(base / "dedup_state.json")
    dispatcher = NotificationDispatcher(
        ledger=ledger,
        dedup=dedup,
        channels={channel.name: channel},
        config=DeliveryConfig(max_attempts=2, initial_backoff_seconds=0.0),
        sleep=lambda _s: None,
        now=lambda: T0,
    )
    return dispatcher, ledger, dedup


def test_dispatch_is_the_single_egress(tmp_path):
    channel = FakeChannel()
    dispatcher, ledger, _ = _dispatcher(tmp_path, channel)
    outcome = dispatcher.dispatch(_event())

    assert outcome.delivered is True
    assert outcome.human_priority == P2
    assert outcome.policy_reason == "open_p2"
    assert outcome.dedup_reason == "first_occurrence"
    assert outcome.idempotency_key == f"{_event().event_id}|feishu"
    assert len(channel.sent) == 1
    assert len(ledger.entries()) == 1


def test_hold_is_recorded_but_never_delivered(tmp_path):
    channel = FakeChannel()
    dispatcher, ledger, _ = _dispatcher(tmp_path, channel)
    outcome = dispatcher.dispatch(_event("hold"))

    assert (outcome.delivered, outcome.human_priority) == (False, P3)
    assert outcome.suppressed == "policy:hold_p3"
    assert channel.sent == []
    assert ledger.entries() == []


def test_persistent_state_is_suppressed_by_dedup(tmp_path):
    channel = FakeChannel()
    dispatcher, _, _ = _dispatcher(tmp_path, channel)
    dispatcher.dispatch(_event())
    outcome = dispatcher.dispatch(_event())

    assert (outcome.delivered, outcome.suppressed) == (False, "dedup:persistent_state")
    assert outcome.occurrence == 2
    assert len(channel.sent) == 1


@pytest.mark.parametrize("source", ["manual", "api"])
def test_manual_and_api_sources_still_travel_the_full_path(tmp_path, source):
    channel = FakeChannel()
    dispatcher, ledger, dedup = _dispatcher(tmp_path, channel)
    outcome = dispatcher.dispatch(_event(source=source))

    assert outcome.delivered is True
    assert len(ledger.entries()) == 1
    assert dedup.snapshot()["alert.signal|symbol:BTCUSDT"]["notified_priority"] == P2
    # No bypass: a second identical manual/api notification is deduplicated too.
    assert dispatcher.dispatch(_event(source=source)).delivered is False


def test_unknown_channel_is_rejected(tmp_path):
    channel = FakeChannel()
    dispatcher, _, _ = _dispatcher(tmp_path, channel)
    with pytest.raises(ValueError, match="no notification channel registered"):
        dispatcher.dispatch(_event(), channel="telegram")


def test_delivery_failure_is_terminal_and_isolated(tmp_path):
    channel = FakeChannel({"ok": False, "error": "network"})
    dispatcher, ledger, dedup = _dispatcher(tmp_path, channel)
    outcome = dispatcher.dispatch(_event())

    assert (outcome.delivered, outcome.terminal, outcome.error) == (False, True, "network")
    assert outcome.attempts == 2
    assert len(ledger.entries()) == 2
    # A failed delivery is not a delivery: the entity stays un-notified.
    assert dedup.snapshot()["alert.signal|symbol:BTCUSDT"]["notified_priority"] is None


def test_dispatch_never_creates_a_second_notification_for_one_delivery(tmp_path):
    channel = FakeChannel()
    dispatcher, ledger, _ = _dispatcher(tmp_path, channel)
    dispatcher.dispatch(_event())
    dispatcher.dispatch(_event())
    assert len(ledger.entries()) == 1


def test_recovery_is_delivered_once(tmp_path):
    channel = FakeChannel()
    dispatcher, _, _ = _dispatcher(tmp_path, channel)
    reversal = dispatcher.dispatch(_event("open_short"))
    assert reversal.human_priority == "P2"  # first observation: no prior direction

    escalated = dispatcher.dispatch(_event("open_long"))
    assert escalated.human_priority == "P1"
    assert escalated.delivered is True

    recovered = dispatcher.dispatch(_event("hold"))
    assert (recovered.delivered, recovered.dedup_reason, recovered.recovered) == (
        True,
        "recovery",
        True,
    )
    assert dispatcher.dispatch(_event("hold")).delivered is False
    assert len(channel.sent) == 3


def test_client_reuse_default_path_uses_feishu_app_client(tmp_path, monkeypatch):
    client = FakeFeishuClient()
    monkeypatch.setattr(
        "sigforge.notifications.adapters.feishu.FeishuAppClient.from_env",
        classmethod(lambda cls: client),
    )
    adapter = FeishuChannelAdapter()
    event = _event()
    result = adapter.send(event, _decision(event))

    assert result["ok"] is True
    assert len(client.cards) == 1
    assert adapter.configured is True


def test_feishu_adapter_is_a_real_client_when_constructed_explicitly():
    adapter = FeishuChannelAdapter(FeishuAppClient(app_id="", app_secret="", receive_id=""))
    assert adapter.configured is False
    event = _event()
    assert adapter.send(event, _decision(event))["error"] == "feishu_app_not_configured"


def test_feishu_adapter_success_and_failure():
    ok_client = FakeFeishuClient()
    event = _event()
    assert FeishuChannelAdapter(ok_client).send(event, _decision(event))["ok"] is True

    bad_client = FakeFeishuClient(result={"ok": False, "error": "rejected"})
    assert FeishuChannelAdapter(bad_client).send(event, _decision(event)) == {
        "ok": False,
        "error": "rejected",
        "channel": "feishu",
    }


def test_feishu_adapter_failure_never_raises():
    class Exploding:
        configured = True

        def send_interactive_card(self, card):  # noqa: ARG002
            raise RuntimeError("feishu down")

    event = _event()
    result = FeishuChannelAdapter(Exploding()).send(event, _decision(event))
    assert result == {"ok": False, "channel": "feishu", "error": "feishu down"}


def test_feishu_card_carries_priority_and_evidence():
    event = _event("open_short")
    decision = NotificationPolicy().evaluate(event)
    card = build_event_card(event, decision)
    content = card["elements"][0]["text"]["content"]
    assert "[P2]" in card["header"]["title"]["content"]
    assert "open_short" in content
    assert "trace:abc" in content


def test_feishu_card_priority_comes_from_the_policy_not_the_producer():
    event = NotificationEvent(
        event_type="runtime.health",
        entity="service",
        entity_id="sigforge-runtime",
        state="degraded",
        source="scheduled",
        observed_at_utc=T0,
        severity_hint="CRITICAL",
        evidence_ref="health:hb.json",
    )
    decision = NotificationPolicy().evaluate(event)
    card = build_event_card(event, decision)
    assert "[P3]" in card["header"]["title"]["content"]
    assert "CRITICAL" in card["elements"][0]["text"]["content"]
