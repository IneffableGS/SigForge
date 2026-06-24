from __future__ import annotations

import json
import os
import time

import httpx

FEISHU_API_BASE = "https://open.feishu.cn/open-apis"

_token_cache: dict[str, tuple[str, float]] = {}


class FeishuAppClient:
    """Send messages via Feishu Open Platform (application bot)."""

    def __init__(
        self,
        app_id: str = "",
        app_secret: str = "",
        receive_id: str = "",
        *,
        receive_id_type: str = "chat_id",
        api_base: str = FEISHU_API_BASE,
    ) -> None:
        self._app_id = app_id.strip()
        self._app_secret = app_secret.strip()
        self._receive_id = receive_id.strip()
        self._receive_id_type = receive_id_type.strip() or "chat_id"
        self._api_base = api_base.rstrip("/")

    @classmethod
    def from_env(cls) -> FeishuAppClient:
        from sigforge.core.config.settings import load_provider_env_settings

        env = load_provider_env_settings()
        receive_id = env.feishu_receive_id or env.feishu_chat_id
        return cls(
            app_id=env.feishu_app_id,
            app_secret=env.feishu_app_secret,
            receive_id=receive_id,
            receive_id_type=env.feishu_receive_id_type or "chat_id",
        )

    @property
    def configured(self) -> bool:
        return bool(self._app_id and self._app_secret and self._receive_id)

    def _tenant_access_token(self) -> str:
        cached = _token_cache.get(self._app_id)
        if cached is not None:
            token, expires_at = cached
            if time.monotonic() < expires_at:
                return token

        url = f"{self._api_base}/auth/v3/tenant_access_token/internal"
        resp = httpx.post(
            url,
            json={"app_id": self._app_id, "app_secret": self._app_secret},
            timeout=15.0,
        )
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("code") != 0:
            raise RuntimeError(payload.get("msg") or "feishu_token_failed")
        token = str(payload["tenant_access_token"])
        expire_sec = int(payload.get("expire", 7200))
        _token_cache[self._app_id] = (token, time.monotonic() + max(expire_sec - 120, 60))
        return token

    def _send_message(self, msg_type: str, content: dict) -> dict:
        if not self.configured:
            return {"ok": False, "error": "feishu_app_not_configured"}
        token = self._tenant_access_token()
        url = f"{self._api_base}/im/v1/messages"
        params = {"receive_id_type": self._receive_id_type}
        body = {
            "receive_id": self._receive_id,
            "msg_type": msg_type,
            "content": json.dumps(content, ensure_ascii=False),
        }
        resp = httpx.post(
            url,
            params=params,
            json=body,
            headers={"Authorization": f"Bearer {token}"},
            timeout=15.0,
        )
        resp.raise_for_status()
        data = resp.json()
        ok = data.get("code") == 0
        return {"ok": ok, "channel": "feishu_app", "response": data}

    def send_interactive_card(self, card: dict) -> dict:
        try:
            return self._send_message("interactive", card)
        except Exception as exc:
            return {"ok": False, "channel": "feishu_app", "error": str(exc)}

    def send_text(self, text: str) -> dict:
        try:
            return self._send_message("text", {"text": text[:4000]})
        except Exception as exc:
            return {"ok": False, "channel": "feishu_app", "error": str(exc)}
