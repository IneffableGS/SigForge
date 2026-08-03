"""Ops notification: Feishu application bot (preferred) + webhook fallback + SMTP."""

from __future__ import annotations

import json
import smtplib
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import Any

from .notify_config import NotifyConfig, load_notify_config

FEISHU_API_BASE = "https://open.feishu.cn/open-apis"
_token_cache: dict[str, tuple[str, float]] = {}


@dataclass
class NotificationResult:
    ok: bool
    channels: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "channels": self.channels}


class OpsNotifier:
    """Independent of Pipeline / OMS / RiskGuard."""

    def __init__(self, config: NotifyConfig | None = None) -> None:
        self.config = config or load_notify_config()

    @property
    def configured(self) -> bool:
        return self.config.feishu_enabled or self.config.smtp_enabled

    def send(
        self,
        *,
        title: str,
        body: str,
        severity: str = "info",
        card: dict[str, Any] | None = None,
    ) -> NotificationResult:
        channels: list[dict[str, Any]] = []
        text = f"{title}\n\n{body}"
        if self.config.feishu_app_enabled:
            channels.append(self._send_feishu_app(text, card=card))
        elif self.config.feishu_webhook_enabled:
            channels.append(self._send_feishu_webhook(text, card=card))
        if self.config.smtp_enabled:
            channels.append(self._send_smtp(title, body))
        if not channels:
            channels.append(
                {
                    "channel": "none",
                    "ok": False,
                    "error": (
                        "configure FEISHU_APP_ID/SECRET/CHAT_ID "
                        "(application bot) or SOAK_SMTP_*"
                    ),
                }
            )
        ok = any(c.get("ok") for c in channels)
        return NotificationResult(ok=ok, channels=channels)

    def send_daily(
        self,
        *,
        title: str,
        body: str,
        verdict: str,
        card: dict[str, Any] | None = None,
    ) -> NotificationResult | None:
        if verdict == "PASS" and not self.config.notify_on_pass:
            return None
        return self.send(title=title, body=body, severity=verdict.lower(), card=card)

    def _http_json(
        self,
        url: str,
        *,
        payload: dict[str, Any],
        headers: dict[str, str] | None = None,
        params: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        if params:
            url = f"{url}?{urllib.parse.urlencode(params)}"
        data = json.dumps(payload).encode("utf-8")
        req_headers = {"Content-Type": "application/json"}
        if headers:
            req_headers.update(headers)
        req = urllib.request.Request(url, data=data, headers=req_headers, method="POST")
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw) if raw else {}

    def _tenant_access_token(self) -> str:
        app_id = self.config.feishu_app_id
        cached = _token_cache.get(app_id)
        if cached is not None:
            token, expires_at = cached
            if time.monotonic() < expires_at:
                return token
        url = f"{FEISHU_API_BASE}/auth/v3/tenant_access_token/internal"
        payload = self._http_json(
            url,
            payload={"app_id": app_id, "app_secret": self.config.feishu_app_secret},
        )
        if payload.get("code") != 0:
            raise RuntimeError(payload.get("msg") or "feishu_token_failed")
        token = str(payload["tenant_access_token"])
        expire_sec = int(payload.get("expire", 7200))
        _token_cache[app_id] = (token, time.monotonic() + max(expire_sec - 120, 60))
        return token

    def _send_feishu_app(
        self, text: str, *, card: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        try:
            token = self._tenant_access_token()
            url = f"{FEISHU_API_BASE}/im/v1/messages"
            if card is not None:
                body = {
                    "receive_id": self.config.feishu_receive_id,
                    "msg_type": "interactive",
                    "content": json.dumps(card, ensure_ascii=False),
                }
            else:
                body = {
                    "receive_id": self.config.feishu_receive_id,
                    "msg_type": "text",
                    "content": json.dumps({"text": text[:4000]}, ensure_ascii=False),
                }
            data = self._http_json(
                url,
                payload=body,
                headers={"Authorization": f"Bearer {token}"},
                params={"receive_id_type": self.config.feishu_receive_id_type},
            )
            ok = data.get("code") == 0
            # Card rejected → fall back to plain text once
            if not ok and card is not None:
                fallback = self._send_feishu_app(text, card=None)
                fallback["fallback_from_card"] = True
                fallback["card_error"] = data
                return fallback
            return {"channel": "feishu_app", "ok": ok, "response": data, "msg_type": body["msg_type"]}
        except Exception as exc:  # noqa: BLE001
            return {"channel": "feishu_app", "ok": False, "error": str(exc)}

    def _send_feishu_webhook(
        self, text: str, *, card: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        if card is not None:
            payload: dict[str, Any] = {"msg_type": "interactive", "card": card}
        else:
            payload = {"msg_type": "text", "content": {"text": text[:3900]}}
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.config.feishu_webhook,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            try:
                parsed: dict[str, Any] = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                parsed = {"raw": raw}
            ok = parsed.get("code", 0) == 0 or parsed.get("StatusCode") == 0
            if not ok and card is not None:
                fallback = self._send_feishu_webhook(text, card=None)
                fallback["fallback_from_card"] = True
                fallback["card_error"] = parsed
                return fallback
            return {
                "channel": "feishu_webhook",
                "ok": ok,
                "response": parsed,
                "msg_type": payload["msg_type"],
            }
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            return {"channel": "feishu_webhook", "ok": False, "error": str(exc)}

    def _send_smtp(self, title: str, body: str) -> dict[str, Any]:
        msg = EmailMessage()
        msg["Subject"] = title
        msg["From"] = self.config.smtp_from
        msg["To"] = self.config.smtp_to
        msg.set_content(body)
        try:
            if self.config.smtp_use_ssl:
                context = ssl.create_default_context()
                with smtplib.SMTP_SSL(
                    self.config.smtp_host, self.config.smtp_port, context=context, timeout=30
                ) as smtp:
                    smtp.login(self.config.smtp_user, self.config.smtp_password)
                    smtp.send_message(msg)
            else:
                with smtplib.SMTP(
                    self.config.smtp_host, self.config.smtp_port, timeout=30
                ) as smtp:
                    smtp.starttls(context=ssl.create_default_context())
                    smtp.login(self.config.smtp_user, self.config.smtp_password)
                    smtp.send_message(msg)
            return {"channel": "smtp", "ok": True}
        except Exception as exc:  # noqa: BLE001
            return {"channel": "smtp", "ok": False, "error": str(exc)}
