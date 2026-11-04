"""E-mail channel adapter and the data.source_health policy rule (HG-NOTIFY-EMAIL-1026)."""

from __future__ import annotations

import json
import smtplib
from datetime import datetime, timezone
from pathlib import Path

from sigforge.notifications.adapters.email import (
    EmailChannelAdapter,
    SmtpSettings,
    build_message,
    load_smtp_settings,
    sender_of,
)
from sigforge.notifications.event import NotificationEvent
from sigforge.notifications.policy import NotificationPolicy

AT = datetime(2026, 10, 26, 8, 0, tzinfo=timezone.utc)
QQ = SmtpSettings(enabled=True, host="smtp.qq.com", port=465, secure=True, auth_user="me@qq.com",
                  auth_pass="code", sender_address="alias@example.org", recipient_emails=["me@qq.com"])


def _event(event_type="data.source_health", state="down", evidence="source_health:x"):
    return NotificationEvent(event_type=event_type, entity="data_source", entity_id="farside_btc", state=state,
                             source="scheduled", observed_at_utc=AT, evidence_ref=evidence,
                             payload={"title": "Farside down", "body": "http_403"})


def test_source_health_changes_go_to_the_daily_report_not_one_mail_each() -> None:
    # HG-NOTIFY-DIGEST-1104 (owner 2026-11-04) replaced HG-NOTIFY-EMAIL-1026
    policy = NotificationPolicy()
    for state in ("down", "degraded", "healthy"):
        assert policy.evaluate(_event(state=state)).human_priority == "P3"
    assert policy.evaluate(_event(evidence=None)).human_priority == "P3"
    assert policy.evaluate(_event(state="unknown")).human_priority == "P3"
    assert policy.evaluate(_event(event_type="runtime.health")).human_priority == "P3"  # unchanged


def test_settings_and_sender_rules(tmp_path: Path) -> None:
    assert not SmtpSettings().configured and QQ.configured
    assert sender_of(QQ) == "me@qq.com"
    other = QQ.model_copy(update={"host": "smtp.example.org"})
    assert sender_of(other) == "alias@example.org"
    assert load_smtp_settings(tmp_path) == SmtpSettings()
    (tmp_path / "notifications").mkdir()
    (tmp_path / "notifications" / "config.json").write_text(json.dumps({"smtp": QQ.model_dump()}), encoding="utf-8")
    assert load_smtp_settings(tmp_path) == QQ


def test_message_rendering() -> None:
    decision = NotificationPolicy().evaluate(_event())
    msg = build_message(_event(), decision, QQ)
    assert msg["Subject"] == "[SigForge P3] Farside down" and msg["To"] == "me@qq.com"
    assert "http_403" in msg.get_content() and "event_id=" in msg.get_content()


def test_send_failures_stay_local() -> None:
    def refuse(settings):
        raise smtplib.SMTPAuthenticationError(535, b"bad authorization code")

    adapter = EmailChannelAdapter(QQ, connect=refuse)
    decision = NotificationPolicy().evaluate(_event())
    result = adapter.send(_event(), decision)
    assert result["ok"] is False and "SMTPAuthenticationError" in result["error"]
    assert adapter.check_connection()["ok"] is False
    assert EmailChannelAdapter(SmtpSettings()).send(_event(), decision)["error"] == "smtp_not_configured"
