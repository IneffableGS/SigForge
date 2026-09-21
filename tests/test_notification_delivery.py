"""M-06 — delivery idempotency, bounded retry, terminal failure, recovery."""
from __future__ import annotations

from datetime import datetime, timezone

from sigforge.notifications.delivery import (
    DeliveryConfig,
    DeliveryLedger,
    attempt_key,
    deliver_message,
    idempotency_key,
)

NOW = datetime(2026, 9, 21, 3, 0, tzinfo=timezone.utc)


def _ledger(tmp_path) -> DeliveryLedger:
    return DeliveryLedger(tmp_path / "notifications" / "delivery_ledger.jsonl")


def _sender(*results):
    queue = list(results)

    def send() -> dict:
        return queue.pop(0)

    return send


def _deliver(tmp_path, send, *, attempts=3, sleeps=None):
    ledger = _ledger(tmp_path)
    outcome = deliver_message(
        send,
        event_id="evt-1",
        channel="feishu",
        ledger=ledger,
        config=DeliveryConfig(max_attempts=attempts, initial_backoff_seconds=1.0),
        sleep=(sleeps.append if sleeps is not None else (lambda _s: None)),
        now=lambda: NOW,
    )
    return outcome, ledger


def test_primary_idempotency_key_is_event_plus_channel():
    assert idempotency_key("evt-1", "feishu") == "evt-1|feishu"
    assert idempotency_key("evt-1", "email") != idempotency_key("evt-1", "feishu")
    assert attempt_key("evt-1", "feishu", 2) == "evt-1|feishu|2"


def test_successful_delivery_records_one_terminal_row(tmp_path):
    outcome, ledger = _deliver(tmp_path, _sender({"ok": True}))
    assert (outcome.delivered, outcome.attempts, outcome.terminal) == (True, 1, True)
    rows = ledger.entries()
    assert len(rows) == 1
    assert rows[0]["success"] is True
    assert rows[0]["terminal"] is True
    assert rows[0]["error"] is None
    assert rows[0]["idempotency_key"] == "evt-1|feishu"
    assert rows[0]["notification_event_id"] == "evt-1"


def test_retry_within_one_dispatch_is_not_a_recovery(tmp_path):
    sleeps: list[float] = []
    outcome, ledger = _deliver(
        tmp_path,
        _sender({"ok": False, "error": "boom"}, {"ok": True}),
        sleeps=sleeps,
    )
    assert (outcome.delivered, outcome.attempts, outcome.recovered) == (True, 2, False)
    assert sleeps == [1.0]
    rows = ledger.entries()
    assert [row["success"] for row in rows] == [False, True]
    assert [row["terminal"] for row in rows] == [False, True]
    assert [row["retry_count"] for row in rows] == [0, 1]


def test_delivery_after_a_terminal_failure_is_marked_recovered(tmp_path):
    ledger = _ledger(tmp_path)
    failed = deliver_message(
        _sender({"ok": False, "error": "down"}, {"ok": False, "error": "down"}),
        event_id="evt-1",
        channel="feishu",
        ledger=ledger,
        config=DeliveryConfig(max_attempts=2),
        sleep=lambda _s: None,
        now=lambda: NOW,
    )
    assert (failed.delivered, failed.terminal) == (False, True)

    recovered = deliver_message(
        _sender({"ok": True}),
        event_id="evt-1",
        channel="feishu",
        ledger=ledger,
        now=lambda: NOW,
    )
    assert (recovered.delivered, recovered.recovered) == (True, True)
    assert ledger.entries()[-1]["recovered"] is True


def test_terminal_failure_after_all_attempts(tmp_path):
    sleeps: list[float] = []
    outcome, ledger = _deliver(
        tmp_path,
        _sender(
            {"ok": False, "error": "a"},
            {"ok": False, "error": "b"},
            {"ok": False, "error": "c"},
        ),
        attempts=3,
        sleeps=sleeps,
    )
    assert (outcome.delivered, outcome.terminal, outcome.error) == (False, True, "c")
    assert outcome.attempts == 3
    assert sleeps == [1.0, 2.0]
    rows = ledger.entries()
    assert len(rows) == 3
    assert rows[-1]["terminal"] is True
    assert rows[-1]["retry_count"] == 2
    assert ledger.has_terminal_failure("evt-1|feishu") is True


def test_delivery_is_idempotent_per_event_and_channel(tmp_path):
    ledger = _ledger(tmp_path)
    first = deliver_message(
        _sender({"ok": True}),
        event_id="evt-1",
        channel="feishu",
        ledger=ledger,
        now=lambda: NOW,
    )
    calls: list[int] = []

    def send() -> dict:
        calls.append(1)
        return {"ok": True}

    second = deliver_message(
        send, event_id="evt-1", channel="feishu", ledger=ledger, now=lambda: NOW
    )
    assert first.delivered is True
    assert (second.delivered, second.skipped, calls) == (True, True, [])
    assert len(ledger.entries()) == 1


def test_other_channel_is_not_blocked(tmp_path):
    ledger = _ledger(tmp_path)
    deliver_message(
        _sender({"ok": True}),
        event_id="evt-1",
        channel="feishu",
        ledger=ledger,
        now=lambda: NOW,
    )
    other = deliver_message(
        _sender({"ok": True}), event_id="evt-1", channel="email", ledger=ledger, now=lambda: NOW
    )
    assert (other.delivered, other.skipped) == (True, False)


def test_backoff_is_bounded_and_monotonic():
    config = DeliveryConfig(
        max_attempts=5,
        initial_backoff_seconds=1.0,
        backoff_multiplier=3.0,
        max_backoff_seconds=6.0,
    )
    assert [config.backoff_for(attempt) for attempt in range(1, 5)] == [1.0, 3.0, 6.0, 6.0]
    assert config.resolved_max_attempts == 5


def test_max_attempts_is_clamped_to_a_safe_range():
    assert DeliveryConfig(max_attempts=0).resolved_max_attempts == 1
    assert DeliveryConfig(max_attempts=99).resolved_max_attempts == 10


def test_config_defaults_are_conservative_and_env_overridable(monkeypatch):
    for name in (
        "SIGFORGE_NOTIFY_MAX_ATTEMPTS",
        "SIGFORGE_NOTIFY_BACKOFF_SECONDS",
        "SIGFORGE_NOTIFY_BACKOFF_MULTIPLIER",
        "SIGFORGE_NOTIFY_MAX_BACKOFF_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)
    assert DeliveryConfig.from_env() == DeliveryConfig()
    monkeypatch.setenv("SIGFORGE_NOTIFY_MAX_ATTEMPTS", "2")
    assert DeliveryConfig.from_env().max_attempts == 2


def test_ledger_records_only_delivery_evidence(tmp_path):
    _, ledger = _deliver(tmp_path, _sender({"ok": True}))
    assert set(ledger.entries()[0]) == {
        "notification_event_id",
        "channel",
        "attempt",
        "attempted_at",
        "success",
        "error",
        "retry_count",
        "terminal",
        "recovered",
        "idempotency_key",
    }
