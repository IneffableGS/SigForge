"""M-03 — ``NotificationDispatcher``: the single notification egress.

The only sanctioned path from business code to a human channel::

    Producer
      -> NotificationEvent
      -> NotificationPolicy        (Human-Disturbance Priority)
      -> NotificationDedupStore    (first / persistent / escalation / recovery)
      -> NotificationDispatcher
      -> ChannelAdapter
      -> DeliveryLedger

Business code must not construct ``FeishuNotifier`` / call ``send_*`` directly
any more; it emits an event and this class decides delivery. ``source=manual``
and ``source=api`` are still allowed to notify a human, but they travel the same
path — policy, dedup, delivery ledger. There is no bypass.

Two independent planes meet here and must not be merged:

* **Human-Disturbance Policy** — should a human be disturbed, and at which
  ``P0/P1/P2/P3``?
* **Delivery Reliability** — was the message actually delivered?

A delivery failure never changes business state; it produces at most a
notification delivery failure and a later recovery.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from datetime import datetime
from typing import Callable, Mapping

from sigforge.notifications.adapters import ChannelAdapter
from sigforge.notifications.dedup import NotificationDedupStore, notifications_dir
from sigforge.notifications.delivery import (
    DeliveryConfig,
    DeliveryLedger,
    deliver_message,
    utc_now,
)
from sigforge.notifications.event import NotificationEvent
from sigforge.notifications.journal import JOURNAL_FILENAME, NotificationJournal
from sigforge.notifications.policy import NotificationPolicy

DEFAULT_CHANNEL = "feishu"


@dataclass(frozen=True)
class DispatchOutcome:
    """Everything an auditor needs about one dispatch decision."""

    event_id: str
    channel: str
    human_priority: str
    policy_reason: str
    delivered: bool
    suppressed: str | None
    dedup_reason: str
    occurrence: int
    attempts: int
    terminal: bool
    recovered: bool
    idempotency_key: str | None
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "event_id": self.event_id,
            "channel": self.channel,
            "human_priority": self.human_priority,
            "policy_reason": self.policy_reason,
            "delivered": self.delivered,
            "suppressed": self.suppressed,
            "dedup_reason": self.dedup_reason,
            "occurrence": self.occurrence,
            "attempts": self.attempts,
            "terminal": self.terminal,
            "recovered": self.recovered,
            "idempotency_key": self.idempotency_key,
            "error": self.error,
        }


class NotificationDispatcher:
    """Single notification egress."""

    def __init__(
        self,
        *,
        ledger: DeliveryLedger,
        dedup: NotificationDedupStore,
        channels: Mapping[str, ChannelAdapter] | None = None,
        policy: NotificationPolicy | None = None,
        config: DeliveryConfig | None = None,
        sleep: Callable[[float], None] = time.sleep,
        now: Callable[[], datetime] = utc_now,
        journal: NotificationJournal | None = None,
    ) -> None:
        self._journal = journal
        self._ledger = ledger
        self._dedup = dedup
        self._channels: dict[str, ChannelAdapter] = dict(channels or {})
        self._policy = policy or NotificationPolicy()
        self._config = config or DeliveryConfig.from_env()
        self._sleep = sleep
        self._now = now

    def register(self, adapter: ChannelAdapter) -> None:
        self._channels[adapter.name] = adapter

    @property
    def channels(self) -> tuple[str, ...]:
        return tuple(sorted(self._channels))

    @classmethod
    def for_data_dir(
        cls,
        data_dir: str | Path,
        *,
        channels: Mapping[str, ChannelAdapter] | None = None,
        **kwargs,
    ) -> NotificationDispatcher:
        """Migration seam: build the dispatcher for one environment's data dir.

        Notification persistence stays inside ``data/<env>/notifications/`` and
        remains independent of DecisionLedger, EventStore and execution truth.
        """
        base = notifications_dir(data_dir)
        return cls(
            ledger=DeliveryLedger(base / "delivery_ledger.jsonl"),
            dedup=NotificationDedupStore(base / "dedup_state.json"),
            channels=channels,
            journal=NotificationJournal(base / JOURNAL_FILENAME),
            **kwargs,
        )

    def _record(self, event: NotificationEvent, decision, *, delivered: bool, suppressed: str | None,
                error: str | None = None) -> None:
        if self._journal is None:
            return
        try:
            self._journal.record(event, human_priority=decision.human_priority, policy_reason=decision.reason,
                                 delivered=delivered, suppressed=suppressed, recorded_at=self._now(), error=error)
        except OSError:  # the journal is an audit view; it never blocks a notification
            pass

    def dispatch(
        self,
        event: NotificationEvent,
        *,
        channel: str = DEFAULT_CHANNEL,
    ) -> DispatchOutcome:
        decision = self._policy.evaluate(
            event, previous_state=self._dedup.previous_state(event)
        )
        dedup_decision = self._dedup.observe(
            event,
            human_priority=decision.human_priority,
            deliverable=decision.deliver,
            now=self._now(),
        )
        if not dedup_decision.deliver:
            suppressed = (
                f"policy:{decision.reason}"
                if not decision.deliver
                else f"dedup:{dedup_decision.reason}"
            )
            self._record(event, decision, delivered=False, suppressed=suppressed)
            return DispatchOutcome(
                event_id=event.event_id,
                channel=channel,
                human_priority=decision.human_priority,
                policy_reason=decision.reason,
                delivered=False,
                suppressed=suppressed,
                dedup_reason=dedup_decision.reason,
                occurrence=dedup_decision.occurrence,
                attempts=0,
                terminal=False,
                recovered=False,
                idempotency_key=None,
            )

        adapter = self._channels.get(channel)
        if adapter is None:
            raise ValueError(
                f"no notification channel registered for {channel!r}; "
                f"registered={self.channels}"
            )
        result = deliver_message(
            lambda: adapter.send(event, decision),
            event_id=event.event_id,
            channel=adapter.name,
            ledger=self._ledger,
            config=self._config,
            sleep=self._sleep,
            now=self._now,
        )
        if result.delivered:
            self._dedup.mark_notified(
                event, human_priority=decision.human_priority, now=self._now()
            )
        self._record(event, decision, delivered=result.delivered, suppressed=None, error=result.error)
        return DispatchOutcome(
            event_id=event.event_id,
            channel=adapter.name,
            human_priority=decision.human_priority,
            policy_reason=decision.reason,
            delivered=result.delivered,
            suppressed=None,
            dedup_reason=dedup_decision.reason,
            occurrence=dedup_decision.occurrence,
            attempts=result.attempts,
            terminal=result.terminal,
            recovered=result.recovered or dedup_decision.recovery,
            idempotency_key=result.idempotency_key,
            error=result.error,
        )
