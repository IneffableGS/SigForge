from __future__ import annotations

from typing import Any


class EventPublisher:
    """Host-gated event publisher. Plugins never receive a naked bus handle."""

    def __init__(self, *, host: Any, plugin_id: str, bus: Any | None = None) -> None:
        self._host = host
        self._plugin_id = plugin_id
        self._bus = bus

    def publish(self, event_type: str, payload: dict[str, Any] | None = None) -> None:
        if self._bus is None:
            raise RuntimeError("EventPublisher has no bus; Host must inject one")
        # Future: Host gate / schema registry before bus.publish
        publish = getattr(self._bus, "publish", None)
        if publish is None:
            raise RuntimeError("injected bus has no publish method")
        publish(event_type, payload or {}, source=self._plugin_id)
