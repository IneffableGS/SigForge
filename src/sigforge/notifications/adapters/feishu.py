"""M-05 — Feishu channel adapter.

Reuses the existing :class:`FeishuAppClient` (``sigforge.notifications.
feishu_app``). HTTP, tenant-token caching, recipient semantics and the
``receive_id_type`` handling already live there; this adapter must not grow a
second implementation of them.

Delivery-only: renders an event (plus the priority accent that tells the human
how loudly to care) and sends it. It never touches business state.
"""

from __future__ import annotations

from typing import Any

from sigforge.notifications.event import NotificationEvent
from sigforge.notifications.feishu_app import FeishuAppClient
from sigforge.notifications.policy import P0, P1, NotificationDecision

CHANNEL_NAME = "feishu"

_CARD_TEMPLATE = {P0: "red", P1: "orange"}
_DEFAULT_TEMPLATE = "blue"
_BODY_LIMIT = 4000

# Presentation-only payload keys. A producer may describe how its own message
# should read; these keys are never read by NotificationPolicy and cannot carry
# a priority. Everything else in ``payload`` is rendered as data.
TITLE_KEY = "title"
BODY_KEY = "body"


def build_event_card(event: NotificationEvent, decision: NotificationDecision) -> dict[str, Any]:
    title = str(
        event.payload.get(TITLE_KEY)
        or f"[{decision.human_priority}] {event.event_type} · {event.entity_id}"
    )
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {"tag": "plain_text", "content": title},
            "template": _CARD_TEMPLATE.get(decision.human_priority, _DEFAULT_TEMPLATE),
        },
        "elements": [
            {
                "tag": "div",
                "text": {"tag": "lark_md", "content": render_event(event, decision)},
            }
        ],
    }


def render_event(event: NotificationEvent, decision: NotificationDecision) -> str:
    body = event.payload.get(BODY_KEY)
    if body:
        return str(body)[:_BODY_LIMIT]
    evidence = event.evidence_ref if event.has_evidence else "MISSING (fail-closed)"
    lines = [
        f"**priority**: {decision.human_priority}",
        f"**state**: {event.state}",
        f"**entity**: {event.entity}:{event.entity_id}",
        f"**source**: {event.source}",
        f"**severity_hint**: {event.severity_hint or '-'}",
        f"**evidence**: {evidence}",
        f"**observed_at_utc**: {event.observed_at_utc.isoformat()}",
    ]
    if event.payload:
        lines.append("")
        lines.extend(
            f"- {key}: {value}"
            for key, value in event.payload.items()
            if key not in {TITLE_KEY, BODY_KEY}
        )
    return "\n".join(lines)[:_BODY_LIMIT]


class FeishuChannelAdapter:
    """Feishu application-bot channel adapter."""

    name = CHANNEL_NAME

    def __init__(self, client: FeishuAppClient | None = None) -> None:
        self._client = client or FeishuAppClient.from_env()

    @property
    def configured(self) -> bool:
        return self._client.configured

    def send(self, event: NotificationEvent, decision: NotificationDecision) -> dict[str, Any]:
        if not self._client.configured:
            return {
                "ok": False,
                "channel": self.name,
                "error": "feishu_app_not_configured",
            }
        try:
            result = dict(
                self._client.send_interactive_card(build_event_card(event, decision))
            )
        except Exception as exc:  # noqa: BLE001 - delivery failure must stay local
            return {"ok": False, "channel": self.name, "error": str(exc)}
        result.setdefault("channel", self.name)
        return result
