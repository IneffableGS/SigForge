"""E-mail channel adapter (SMTP, standard library).

Settings come from the ``smtp`` section of ``<data_dir>/notifications/config.json``
(edited on the settings page through ``/api/notifications/config``). Like every
adapter it renders and sends only: the policy has already decided whether a
human is disturbed. A send failure is returned as ``ok: false``, never raised.
"""

from __future__ import annotations

import json
import smtplib
import ssl
from collections.abc import Callable
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from sigforge.notifications.adapters.feishu import BODY_KEY, TITLE_KEY, render_event
from sigforge.notifications.event import NotificationEvent
from sigforge.notifications.policy import NotificationDecision

CHANNEL_NAME = "email"
CONFIG_FILENAME = "config.json"
TIMEOUT_S = 20.0


class SmtpSettings(BaseModel):
    model_config = ConfigDict(extra="ignore")

    enabled: bool = False
    host: str = ""
    port: int = Field(default=587, ge=1, le=65535, strict=True)
    secure: bool = False  # True: implicit TLS (465); False: STARTTLS when offered
    auth_user: str = ""
    auth_pass: str = ""
    sender_address: str = ""
    recipient_emails: list[str] = []

    @property
    def configured(self) -> bool:
        return bool(self.enabled and self.host and (self.sender_address or self.auth_user)
                    and self.recipient_emails)


def load_smtp_settings(data_dir: str | Path) -> SmtpSettings:
    from sigforge.notifications.dedup import notifications_dir

    path = notifications_dir(data_dir) / CONFIG_FILENAME
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return SmtpSettings()
    return SmtpSettings(**((raw or {}).get("smtp") or {}))


# Servers that reject a From address other than the authenticated account
# (QQ Mail answers 501). There the login account is always the sender.
_SENDER_MUST_BE_LOGIN = ("smtp.qq.com", "smtp.exmail.qq.com", "smtp.163.com", "smtp.126.com")


def sender_of(settings: SmtpSettings) -> str:
    if settings.auth_user and settings.host.lower() in _SENDER_MUST_BE_LOGIN:
        return settings.auth_user
    return settings.sender_address or settings.auth_user


SUBJECT_KEY = "subject"  # a complete subject line (the daily report), used verbatim
HTML_KEY = "html"  # an HTML alternative to the plain-text body


def build_message(event: NotificationEvent, decision: NotificationDecision, settings: SmtpSettings) -> EmailMessage:
    msg = EmailMessage()
    if event.payload.get(SUBJECT_KEY):
        msg["Subject"] = str(event.payload[SUBJECT_KEY])
    else:
        title = str(event.payload.get(TITLE_KEY) or f"[{decision.human_priority}] {event.event_type} · {event.entity_id}")
        msg["Subject"] = f"[SigForge {decision.human_priority}] {title}"
    msg["From"] = sender_of(settings)
    msg["To"] = ", ".join(settings.recipient_emails)
    body = render_event(event, decision) if not event.payload.get(BODY_KEY) else str(event.payload[BODY_KEY])
    msg.set_content(
        f"{body}\n\n--\nevent_id={event.event_id} priority={decision.human_priority} "
        f"reason={decision.reason} observed_at_utc={event.observed_at_utc.isoformat()}\n"
    )
    if event.payload.get(HTML_KEY):
        msg.add_alternative(str(event.payload[HTML_KEY]), subtype="html")
    return msg


SmtpFactory = Callable[[SmtpSettings], smtplib.SMTP]


def _connect(settings: SmtpSettings) -> smtplib.SMTP:
    context = ssl.create_default_context()
    if settings.secure:
        server: smtplib.SMTP = smtplib.SMTP_SSL(settings.host, settings.port, timeout=TIMEOUT_S, context=context)
    else:
        server = smtplib.SMTP(settings.host, settings.port, timeout=TIMEOUT_S)
        server.ehlo()
        if server.has_extn("starttls"):
            server.starttls(context=context)
            server.ehlo()
    if settings.auth_user:
        server.login(settings.auth_user, settings.auth_pass)
    return server


class EmailChannelAdapter:
    name = CHANNEL_NAME

    def __init__(self, settings: SmtpSettings, *, connect: SmtpFactory | None = None) -> None:
        self._settings = settings
        self._connect_override = connect

    def _connect(self, settings: SmtpSettings) -> smtplib.SMTP:
        return (self._connect_override or _connect)(settings)

    @classmethod
    def for_data_dir(cls, data_dir: str | Path) -> EmailChannelAdapter:
        return cls(load_smtp_settings(data_dir))

    @property
    def configured(self) -> bool:
        return self._settings.configured

    def check_connection(self) -> dict[str, Any]:
        """Connect and log in without sending anything (settings-page diagnostic)."""
        if not self.configured:
            return {"ok": False, "channel": self.name, "error": "smtp_not_configured"}
        try:
            server = self._connect(self._settings)
            server.quit()
        except Exception as exc:  # noqa: BLE001 - diagnostics report, never raise
            return {"ok": False, "channel": self.name, "error": f"{type(exc).__name__}: {exc}"}
        return {"ok": True, "channel": self.name}

    def send(self, event: NotificationEvent, decision: NotificationDecision) -> dict[str, Any]:
        if not self.configured:
            return {"ok": False, "channel": self.name, "error": "smtp_not_configured"}
        try:
            server = self._connect(self._settings)
            try:
                refused = server.send_message(build_message(event, decision, self._settings))
            finally:
                server.quit()
        except Exception as exc:  # noqa: BLE001 - delivery failure must stay local
            return {"ok": False, "channel": self.name, "error": f"{type(exc).__name__}: {exc}"}
        if refused:
            return {"ok": False, "channel": self.name, "error": f"recipients refused: {sorted(refused)}"}
        return {"ok": True, "channel": self.name, "recipients": len(self._settings.recipient_emails)}
