"""Notification channel adapters.

An adapter is the only place that knows how to talk to one transport. It renders
and sends; it never decides whether a human should be disturbed, and it never
writes business state.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from sigforge.notifications.event import NotificationEvent


@runtime_checkable
class ChannelAdapter(Protocol):
    """Channel port consumed by :class:`NotificationDispatcher`."""

    name: str

    def send(self, event: NotificationEvent) -> dict: ...


__all__ = ["ChannelAdapter"]
