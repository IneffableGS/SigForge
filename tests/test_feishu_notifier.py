from __future__ import annotations

import json

import httpx
import pytest

from sigforge.notifications.feishu import FeishuNotifier, build_report_card
from sigforge.notifications.feishu_app import FeishuAppClient
from types import SimpleNamespace


def _sample_report():
    return SimpleNamespace(
        symbol="BTC/USDT",
        core_conclusion=SimpleNamespace(bias="bullish"),
    )


def test_build_report_card():
    card = build_report_card(_sample_report(), "## body")
    assert card["header"]["template"] == "blue"
    assert "BTC/USDT" in card["header"]["title"]["content"]


def test_app_client_not_configured():
    client = FeishuAppClient()
    assert client.configured is False
    assert client.send_text("hi")["ok"] is False


def test_notifier_prefers_app_over_webhook(monkeypatch):
    class FakeApp:
        configured = True
        channel = "feishu_app"

        def send_interactive_card(self, card):
            return {"ok": True, "channel": "feishu_app"}

        def send_text(self, text):
            return {"ok": True, "channel": "feishu_app", "text": text}

    notifier = FeishuNotifier(webhook_url="https://example.com/hook", app_client=FakeApp())
    assert notifier.channel == "feishu_app"
    result = notifier.send_report(_sample_report(), "md")
    assert result["ok"] is True
    assert result["channel"] == "feishu_app"


def test_app_send_message_mock(monkeypatch):
    client = FeishuAppClient(
        app_id="cli_test",
        app_secret="sec_test",
        receive_id="oc_test_chat",
    )

    def fake_post(url, **kwargs):
        class Resp:
            def raise_for_status(self):
                return None

            def json(self):
                if "tenant_access_token" in url:
                    return {"code": 0, "tenant_access_token": "t-token", "expire": 7200}
                body = kwargs.get("json") or {}
                assert body["receive_id"] == "oc_test_chat"
                assert kwargs["params"]["receive_id_type"] == "chat_id"
                content = json.loads(body["content"])
                assert "text" in content
                return {"code": 0, "data": {"message_id": "om_1"}}

        return Resp()

    monkeypatch.setattr(httpx, "post", fake_post)
    result = client.send_text("hello SigForge")
    assert result["ok"] is True
    assert result["channel"] == "feishu_app"
