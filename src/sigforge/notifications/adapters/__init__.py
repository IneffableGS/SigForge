"""Notification channel adapters.

An adapter is the only place that knows how to talk to one transport. It renders
and sends; it never decides whether a human should be disturbed, and it never
writes business state.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from sigforge.notifications.event import NotificationEvent
from sigforge.notifications.policy import NotificationDecision


@runtime_checkable
class ChannelAdapter(Protocol):
    """Channel port consumed by :class:`NotificationDispatcher`.

    The adapter renders and sends. It receives the policy verdict so it can show
    the human how loudly to care; it never computes a priority itself.
    """

    name: str

    def send(self, event: NotificationEvent, decision: NotificationDecision) -> dict: ...


__all__ = ["ChannelAdapter"]
