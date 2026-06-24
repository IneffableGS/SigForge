from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx

from sigforge.notifications.feishu_app import FeishuAppClient


def test_feishu_app_not_configured():
    client = FeishuAppClient(app_id="", app_secret="", receive_id="")
    assert client.configured is False
    resp = client.send_text("hello")
    assert resp["ok"] is False
    assert resp["error"] == "feishu_app_not_configured"


def test_feishu_app_send_text_success():
    client = FeishuAppClient(
        app_id="cli_test",
        app_secret="secret",
        receive_id="ou_xxx",
        receive_id_type="open_id",
    )
    token_resp = MagicMock()
    token_resp.raise_for_status = MagicMock()
    token_resp.json.return_value = {
        "code": 0,
        "tenant_access_token": "t0",
        "expire": 7200,
    }
    msg_resp = MagicMock()
    msg_resp.raise_for_status = MagicMock()
    msg_resp.json.return_value = {"code": 0, "msg": "success"}

    with patch("sigforge.notifications.feishu_app.httpx.post", side_effect=[token_resp, msg_resp]) as post:
        resp = client.send_text("开仓提醒测试")

    assert resp["ok"] is True
    assert resp["channel"] == "feishu_app"
    assert post.call_count == 2
    _, kwargs = post.call_args_list[1]
    assert kwargs["headers"]["Authorization"] == "Bearer t0"
    assert kwargs["params"]["receive_id_type"] == "open_id"


def test_feishu_app_token_failure():
    client = FeishuAppClient(app_id="id", app_secret="sec", receive_id="cid")
    token_resp = MagicMock()
    token_resp.raise_for_status = MagicMock()
    token_resp.json.return_value = {"code": 999, "msg": "bad creds"}

    with patch("sigforge.notifications.feishu_app.httpx.post", return_value=token_resp):
        resp = client.send_interactive_card({"elements": []})

    assert resp["ok"] is False
    assert "bad creds" in resp["error"]
