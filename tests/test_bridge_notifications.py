"""/api/notifications/* bridge: persisted masked config, real dispatcher results, no fake e-mail.

Offline: the Feishu adapter and the SMTP connection are replaced by recording fakes.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from sigforge.api import bridge_notifications
from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app

API_KEY = "k"
AUTH = {"X-API-Key": API_KEY}
WEBHOOK = "https://open.feishu.cn/open-apis/bot/v2/hook/abcdef0123456789"


class FakeFeishu:
    name = "feishu"

    def __init__(self, ok: bool = True, configured: bool = True):
        self.ok = ok
        self.configured = configured
        self.sent: list = []

    def send(self, event, decision):
        self.sent.append((event, decision))
        return {"ok": self.ok, "channel": self.name, **({} if self.ok else {"error": "feishu_down"})}


@pytest.fixture
def fake(monkeypatch):
    adapter = FakeFeishu()
    monkeypatch.setattr(bridge_notifications, "_feishu_adapter", lambda: adapter)
    monkeypatch.setenv("SIGFORGE_NOTIFY_MAX_ATTEMPTS", "1")
    return adapter


@pytest.fixture
def sf(tmp_path):
    return build_paper_app(data_dir=tmp_path / "data", static_data=True, with_execution=False)


@pytest.fixture
def client(sf, fake):
    # Notification config reads need the key too (it lists SMTP user/recipients).
    return TestClient(create_app(sf, api_key=API_KEY), headers=AUTH)


def _config_file(sf):
    return sf.data_dir / "notifications" / "config.json"


def _save(client, **sections):
    return client.post("/api/notifications/config", json=sections, headers=AUTH)


def test_defaults_are_unpersisted_and_disabled(client, sf):
    body = client.get("/api/notifications/config").json()
    assert body["persisted"] is False
    assert body["smtp"]["enabled"] is False and body["smtp"]["recipient_emails"] == []
    assert body["feishu"]["enabled"] is False and body["feishu"]["webhook_url"] == ""
    assert body["rules"]["aggregation_window_minutes"] == 5
    assert body["email_supported"] is True and body["email_channel"]["configured"] is False
    assert body["feishu_channel"]["webhook_delivery"] is False
    assert not _config_file(sf).exists()


def test_reads_and_writes_require_the_api_key(client, sf):
    with TestClient(client.app) as anon:
        assert anon.get("/api/notifications/config").status_code == 401
        for path in ("/api/notifications/config", "/api/notifications/test", "/api/notifications/dispatch"):
            assert anon.post(path, json={"channel": "FEISHU"}).status_code == 401, path
    assert not _config_file(sf).exists()


def test_config_persists_and_masks_secrets(client, sf):
    res = _save(
        client,
        smtp={"enabled": True, "host": "smtp.example.org", "port": 465, "auth_user": "ops", "auth_pass": "pw-1",
              "recipient_emails": ["ops@example.org"]},
        feishu={"enabled": True, "webhook_url": WEBHOOK, "sign_secret": "sign-1"},
        rules={"aggregation_window_minutes": 15},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["persisted"] is True
    assert body["smtp"]["auth_pass"] == "********"
    assert body["feishu"]["sign_secret"] == "********"
    assert body["feishu"]["webhook_url"] == "https://open.feishu.cn/ope***6789"
    assert "abcdef" not in json.dumps(body)
    assert body["rules"]["aggregation_window_minutes"] == 15

    stored = json.loads(_config_file(sf).read_text(encoding="utf-8"))
    assert stored["smtp"]["auth_pass"] == "pw-1"
    assert stored["feishu"]["webhook_url"] == WEBHOOK
    assert client.get("/api/notifications/config").json()["feishu"]["webhook_url"] == body["feishu"]["webhook_url"]

    # The UI posts the masked values back: stored secrets must survive.
    again = _save(client, smtp=body["smtp"], feishu=body["feishu"], rules={"notify_daily_summary": True})
    assert again.status_code == 200
    stored = json.loads(_config_file(sf).read_text(encoding="utf-8"))
    assert stored["smtp"]["auth_pass"] == "pw-1"
    assert stored["feishu"]["webhook_url"] == WEBHOOK
    assert stored["feishu"]["sign_secret"] == "sign-1"
    assert stored["rules"]["aggregation_window_minutes"] == 15
    assert stored["rules"]["notify_daily_summary"] is True


@pytest.mark.parametrize(
    "sections",
    [
        {"rules": {"aggregation_window_minutes": 0}},
        {"rules": {"aggregation_window_minutes": 1441}},
        {"rules": {"aggregation_window_minutes": "5"}},
        {"rules": {"aggregation_window_minutes": 2.5}},
        {"smtp": {"port": 0}},
    ],
)
def test_invalid_config_is_rejected_and_not_persisted(client, sf, sections):
    res = _save(client, **sections)
    assert res.status_code == 422
    assert res.json()["error"].startswith("NOTIFICATION_CONFIG_INVALID")
    assert not _config_file(sf).exists()


@pytest.mark.parametrize("minutes", [1, 1440])
def test_window_bounds_are_inclusive(client, minutes):
    assert _save(client, rules={"aggregation_window_minutes": minutes}).status_code == 200


class FakeSmtp:
    def __init__(self):
        self.sent: list = []
        self.quit_called = 0

    def send_message(self, msg):
        self.sent.append(msg)
        return {}

    def quit(self):
        self.quit_called += 1


@pytest.fixture
def smtp(monkeypatch):
    from sigforge.notifications.adapters.email import EmailChannelAdapter, SmtpSettings

    server = FakeSmtp()
    monkeypatch.setattr(bridge_notifications, "_email_adapter",
                        lambda config: EmailChannelAdapter(SmtpSettings(**config["smtp"]), connect=lambda s: server))
    return server


SMTP_ON = {"enabled": True, "host": "smtp.example.org", "port": 587, "auth_user": "u@example.org",
           "auth_pass": "pw", "recipient_emails": ["ops@example.org"]}


def test_email_test_checks_the_connection_without_sending(client, smtp):
    body = client.post("/api/notifications/test", json={"channel": "EMAIL"}, headers=AUTH).json()
    assert body["success"] is False and body["error"] == "smtp_not_configured"
    _save(client, smtp=SMTP_ON)
    body = client.post("/api/notifications/test", json={"channel": "EMAIL"}, headers=AUTH).json()
    assert body["success"] is True and body["message_sent"] is False and body["check"] == "connect_and_login_only"
    assert smtp.sent == [] and smtp.quit_called == 1


def test_feishu_test_reports_the_real_dispatcher_verdict(client, fake, sf):
    body = client.post("/api/notifications/test", json={"channel": "FEISHU"}, headers=AUTH).json()
    # NotificationPolicy maps non-signal states to P3 (recorded, not delivered).
    assert body["success"] is False
    assert body["error"].startswith("SUPPRESSED: policy:")
    assert body["dispatch"]["human_priority"] == "P3"
    assert fake.sent == []
    assert not (sf.data_dir / "notifications" / "delivery_ledger.jsonl").exists()


def test_unknown_test_channel_is_rejected(client):
    assert client.post("/api/notifications/test", json={"channel": "SMS"}, headers=AUTH).status_code == 422


def test_dispatch_with_no_enabled_channel_sends_nothing(client, fake):
    body = client.post(
        "/api/notifications/dispatch", json={"severity": "WARNING", "title": "t", "message": "m"}, headers=AUTH
    ).json()
    assert body == {"aggregated": False, "results": [], "dispatched": False,
                    "reason": "no channel enabled in the notification config"}
    assert fake.sent == []


def _open_signal(**extra):
    return {"severity": "INFO", "category": "EXECUTION", "title": "BTC open long", "message": "signal",
            "state": "open_long", "evidence_ref": "signal:abc", "entity_id": "BTCUSDT", **extra}


def test_dispatch_delivers_through_the_dispatcher(client, fake, sf):
    _save(client, feishu={"enabled": True})
    body = client.post("/api/notifications/dispatch", json=_open_signal(), headers=AUTH).json()
    [result] = body["results"]
    assert result["channel"] == "FEISHU"
    assert result["success"] is True
    assert result["dispatch"]["human_priority"] == "P2"
    assert len(fake.sent) == 1
    ledger = (sf.data_dir / "notifications" / "delivery_ledger.jsonl").read_text(encoding="utf-8")
    assert '"success": true' in ledger


def test_dispatch_reports_a_delivery_failure(client, fake):
    fake.ok = False
    _save(client, feishu={"enabled": True})
    [result] = client.post("/api/notifications/dispatch", json=_open_signal(), headers=AUTH).json()["results"]
    assert result["success"] is False
    assert result["error"] == "feishu_down"


def test_dispatch_email_goes_through_the_policy(client, fake, smtp):
    _save(client, smtp=SMTP_ON)
    [suppressed] = client.post(
        "/api/notifications/dispatch", json={"title": "t", "message": "m"}, headers=AUTH
    ).json()["results"]
    assert suppressed["channel"] == "EMAIL" and suppressed["success"] is False
    assert suppressed["error"].startswith("SUPPRESSED: policy:") and smtp.sent == []
    [sent] = client.post("/api/notifications/dispatch", json=_open_signal(), headers=AUTH).json()["results"]
    assert sent["success"] is True and sent["dispatch"]["human_priority"] == "P2"
    [msg] = smtp.sent
    assert msg["To"] == "ops@example.org" and msg["Subject"].startswith("[SigForge P2]")


@pytest.mark.parametrize("body", [{"message": "m"}, {"title": "t"}, {"title": "t", "message": "m", "severity": "LOUD"}])
def test_dispatch_validates_the_alert(client, body):
    assert client.post("/api/notifications/dispatch", json=body, headers=AUTH).status_code == 422


# ---------------------------------------------------------------- alerts page (CHG-2026-11-021)


def _journal_rows(data_dir, rows):
    path = data_dir / "notifications" / "events.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def test_alert_history_is_newest_first_filterable_and_counted(tmp_path):
    from fastapi.testclient import TestClient

    from sigforge.api.app import create_app
    from sigforge.application.factory import build_paper_app

    data_dir = tmp_path / "data"
    sf = build_paper_app(data_dir=data_dir, static_data=True, with_execution=False)
    client = TestClient(create_app(sf, api_key="k"), headers={"X-API-Key": "k"})
    _journal_rows(data_dir, [
        {"recorded_at": "2026-11-09T00:45:00+00:00", "event_type": "experimental_live.summary", "state": "rebalance_done",
         "human_priority": "P2", "delivered": True, "title": "调仓完成"},
        {"recorded_at": "2026-11-09T01:00:00+00:00", "event_type": "data.source_health", "state": "down",
         "human_priority": "P3", "delivered": False, "suppressed": "policy:data_source_health_p3", "title": "x"},
        {"recorded_at": "2026-11-09T02:00:00+00:00", "event_type": "experimental_live.alert", "state": "stopped",
         "human_priority": "P0", "delivered": True, "title": "止损触发"},
    ])
    body = client.get("/api/notifications/history").json()
    assert [r["state"] for r in body["events"]] == ["stopped", "down", "rebalance_done"]
    assert body["counts"] == {"P0": 1, "P2": 1, "P3": 1} and body["total"] == 3
    p0 = client.get("/api/notifications/history?priority=P0").json()["events"]
    assert [r["title"] for r in p0] == ["止损触发"]
    assert TestClient(client.app).get("/api/notifications/history").status_code == 401
    assert client.get("/api/notifications/history?priority=P9").status_code == 422
