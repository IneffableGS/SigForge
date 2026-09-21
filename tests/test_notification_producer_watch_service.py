"""Wave 1 producer migration: WatchService no longer owns Feishu egress."""
from __future__ import annotations

import ast
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.application.alerts.engine import AlertCandidate
from sigforge.application.alerts.watch_service import WatchService, build_alert_event
from sigforge.core.config.settings import AlertSettings
from sigforge.notifications.dispatcher import NotificationDispatcher
from sigforge.notifications.event import NotificationEvent
from sigforge.notifications.policy import P1, P2, P3, NotificationPolicy

REPO_ROOT = Path(__file__).resolve().parents[1]
WATCH_SERVICE = REPO_ROOT / "src" / "sigforge" / "application" / "alerts" / "watch_service.py"

T0 = datetime(2026, 9, 21, 3, 0, tzinfo=timezone.utc)
POLICY = NotificationPolicy()


class RecordingChannel:
    name = "feishu"

    def __init__(self) -> None:
        self.sent: list[NotificationEvent] = []

    def send(self, event: NotificationEvent, decision) -> dict:
        self.sent.append(event)
        return {"ok": True}


def _candidate(action: str = "open_long", *, trace_id: str = "abc123") -> AlertCandidate:
    return AlertCandidate(
        symbol="BTC/USDT",
        timeframe="1h",
        action=action,
        bias="bullish",
        confidence=0.81,
        risk_approved=True,
        trace_id=trace_id,
    )


def _event(action: str = "open_long", *, trace_id: str = "abc123") -> NotificationEvent:
    return build_alert_event(
        _candidate(action, trace_id=trace_id),
        body="🟢 **做多提醒** · `BTC/USDT` · `1h`",
        title="🟢 做多 · BTC/USDT",
        observed_at=T0,
    )


def test_watch_service_emits_runtime_facts_only():
    event = _event()
    assert event.event_type == "alert.signal"
    assert event.entity_id == "BTC/USDT"
    assert event.source == "runtime"
    assert event.evidence_ref == "trace:abc123"
    assert event.payload["title"] == "🟢 做多 · BTC/USDT"
    assert "做多提醒" in event.payload["body"]
    # D3: the producer cannot express a human-disturbance priority.
    assert not hasattr(event, "human_priority")
    assert event.severity_hint is None


@pytest.mark.parametrize(
    "action,state",
    [("open_long", "open_long"), ("open_short", "open_short"), ("hold", "hold")],
)
def test_action_maps_to_canonical_signal_state(action, state):
    assert _event(action).state == state


def test_hold_is_p3_and_not_an_immediate_alert():
    decision = POLICY.evaluate(_event("hold"))
    assert (decision.human_priority, decision.deliver, decision.reason) == (P3, False, "hold_p3")


def test_normal_open_is_p2():
    decision = POLICY.evaluate(_event("open_long"))
    assert (decision.human_priority, decision.deliver) == (P2, True)


def test_open_without_trace_evidence_fails_closed():
    event = _event("open_long", trace_id="")
    decision = POLICY.evaluate(event)
    assert event.evidence_ref is None
    assert (decision.human_priority, decision.deliver) == (P3, False)
    assert decision.reason == "missing_evidence_fail_closed"


def test_direction_reversal_is_p1():
    decision = POLICY.evaluate(_event("open_short"), previous_state="open_long")
    assert (decision.human_priority, decision.deliver) == (P1, True)


def test_watch_service_dispatch_reaches_policy_dedup_adapter_and_ledger(tmp_path):
    channel = RecordingChannel()
    dispatcher = NotificationDispatcher.for_data_dir(
        tmp_path, channels={channel.name: channel}, now=lambda: T0, sleep=lambda _s: None
    )
    outcome = dispatcher.dispatch(_event())

    assert (outcome.delivered, outcome.human_priority, outcome.channel) == (True, P2, "feishu")
    assert len(channel.sent) == 1
    ledger = (tmp_path / "notifications" / "delivery_ledger.jsonl").read_text(encoding="utf-8")
    assert channel.sent[0].event_id in ledger


def test_reversal_through_the_dispatcher_is_p1(tmp_path):
    channel = RecordingChannel()
    dispatcher = NotificationDispatcher.for_data_dir(
        tmp_path, channels={channel.name: channel}, now=lambda: T0, sleep=lambda _s: None
    )
    assert dispatcher.dispatch(_event("open_long")).human_priority == P2
    reversal = dispatcher.dispatch(_event("open_short"))
    assert (reversal.human_priority, reversal.delivered) == (P1, True)
    assert len(channel.sent) == 2


def test_same_event_is_not_delivered_twice(tmp_path):
    channel = RecordingChannel()
    dispatcher = NotificationDispatcher.for_data_dir(
        tmp_path, channels={channel.name: channel}, now=lambda: T0, sleep=lambda _s: None
    )
    first = dispatcher.dispatch(_event())
    second = dispatcher.dispatch(_event())

    assert first.delivered is True
    assert (second.delivered, second.suppressed) == (False, "dedup:persistent_state")
    assert len(channel.sent) == 1


def test_delivery_failure_leaves_trading_state_untouched(tmp_path):
    class FailingChannel:
        name = "feishu"

        def send(self, event, decision) -> dict:
            return {"ok": False, "error": "feishu down"}

    alert_state = tmp_path / "alert_state.json"
    alert_state.write_text('{"BTC/USDT|1h": {"action": "open_long"}}', encoding="utf-8")
    before = alert_state.read_bytes()

    dispatcher = NotificationDispatcher.for_data_dir(
        tmp_path,
        channels={"feishu": FailingChannel()},
        sleep=lambda _s: None,
        now=lambda: T0,
    )
    outcome = dispatcher.dispatch(_event())
    assert (outcome.delivered, outcome.terminal) == (False, True)
    assert alert_state.read_bytes() == before


def test_watch_service_uses_the_dispatcher_not_a_notifier(tmp_path):
    app = SimpleNamespace(settings=SimpleNamespace(alerts=AlertSettings()), data_dir=tmp_path)
    service = WatchService(app)

    assert isinstance(service._dispatcher, NotificationDispatcher)
    assert service._dispatcher.channels == ("feishu",)
    assert not hasattr(service, "_notifier")


def test_watch_service_has_no_direct_feishu_egress():
    """Static guard: the producer must not own Feishu delivery any more."""
    tree = ast.parse(WATCH_SERVICE.read_text(encoding="utf-8"))
    referenced: set[str] = set()
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            referenced.add(node.id)
        elif isinstance(node, ast.Attribute):
            referenced.add(node.attr)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
        elif isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)

    for forbidden in ("FeishuNotifier", "FeishuAppClient", "send_alert", "send_report", "send_text"):
        assert forbidden not in referenced, f"direct egress call: {forbidden}"
    assert "sigforge.notifications.feishu" not in imported
    assert "sigforge.notifications.dispatcher" in imported
