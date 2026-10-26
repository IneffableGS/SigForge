from __future__ import annotations

import logging
import os
from typing import Any, Protocol

import httpx

from sigforge.notifications.feishu_app import FeishuAppClient

logger = logging.getLogger(__name__)


class AnalysisReport(Protocol):
    """Structural view of ``layer4_decision.reports.schema.AnalysisReport`` (only
    attribute access is needed here, so notifications does not import layer4 - OI-13)."""

    symbol: str
    core_conclusion: Any


def build_report_card(report: AnalysisReport, markdown: str) -> dict:
    title = f"SigForge {report.symbol} — {report.core_conclusion.bias}"
    template = (
        "blue"
        if report.core_conclusion.bias == "bullish"
        else "red"
        if report.core_conclusion.bias == "bearish"
        else "grey"
    )
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {"tag": "plain_text", "content": title},
            "template": template,
        },
        "elements": [
            {
                "tag": "div",
                "text": {"tag": "lark_md", "content": markdown[:4000]},
            }
        ],
    }


class FeishuNotifier:
    """Push reports via Feishu application bot (Open API) or group webhook."""

    def __init__(
        self,
        webhook_url: str | None = None,
        *,
        app_client: FeishuAppClient | None = None,
    ) -> None:
        self._app = app_client or FeishuAppClient.from_env()
        self._url = webhook_url or os.getenv("LARK_WEBHOOK_URL", "") or os.getenv("FEISHU_WEBHOOK_URL", "")

    @property
    def configured(self) -> bool:
        return self._app.configured or bool(self._url)

    @property
    def channel(self) -> str:
        if self._app.configured:
            return "feishu_app"
        if self._url:
            return "feishu_webhook"
        return "none"

    def send_report(self, report: AnalysisReport, markdown: str) -> dict:
        card = build_report_card(report, markdown)
        if self._app.configured:
            try:
                return self._log_result(
                    "send_report", "feishu_app", self._app.send_interactive_card(card)
                )
            except Exception as exc:  # noqa: BLE001
                logger.error("feishu send_report failed: %s", exc)
                return {"ok": False, "channel": "feishu_app", "error": str(exc)}
        if not self._url:
            logger.warning("feishu send_report skipped: no channel configured")
            return {
                "ok": False,
                "error": "Configure FEISHU_APP_ID/SECRET/CHAT_ID or LARK_WEBHOOK_URL",
            }
        payload = {"msg_type": "interactive", "card": card}
        try:
            resp = httpx.post(self._url, json=payload, timeout=15.0)
            resp.raise_for_status()
            data = resp.json()
            return self._log_result(
                "send_report",
                "feishu_webhook",
                {"ok": data.get("code", 0) == 0, "channel": "feishu_webhook", "response": data},
            )
        except Exception as exc:
            logger.error("feishu send_report failed: %s", exc)
            return {"ok": False, "channel": "feishu_webhook", "error": str(exc)}

    def send_text(self, text: str) -> dict:
        if self._app.configured:
            try:
                return self._log_result("send_text", "feishu_app", self._app.send_text(text))
            except Exception as exc:  # noqa: BLE001
                logger.error("feishu send_text failed: %s", exc)
                return {"ok": False, "channel": "feishu_app", "error": str(exc)}
        if not self._url:
            logger.warning("feishu send_text skipped: no channel configured")
            return {
                "ok": False,
                "error": "Configure FEISHU_APP_ID/SECRET/CHAT_ID or LARK_WEBHOOK_URL",
            }
        payload = {"msg_type": "text", "content": {"text": text[:4000]}}
        try:
            resp = httpx.post(self._url, json=payload, timeout=15.0)
            resp.raise_for_status()
            return self._log_result(
                "send_text", "feishu_webhook", {"ok": True, "channel": "feishu_webhook"}
            )
        except Exception as exc:
            logger.error("feishu send_text failed: %s", exc)
            return {"ok": False, "channel": "feishu_webhook", "error": str(exc)}

    def send_alert(self, markdown: str, *, symbol: str, action: str) -> dict:
        title = f"{'🟢 做多' if action == 'open_long' else '🔴 做空'} · {symbol}"
        card = {
            "config": {"wide_screen_mode": True},
            "header": {
                "title": {"tag": "plain_text", "content": title},
                "template": "blue" if action == "open_long" else "red",
            },
            "elements": [{"tag": "div", "text": {"tag": "lark_md", "content": markdown[:4000]}}],
        }
        if self._app.configured:
            try:
                out = self._app.send_interactive_card(card)
                out["channel"] = "feishu_app"
                return self._log_result("send_alert", "feishu_app", out)
            except Exception as exc:  # noqa: BLE001
                logger.error("feishu send_alert failed: %s", exc)
                return {"ok": False, "channel": "feishu_app", "error": str(exc)}
        return self.send_text(markdown)

    @staticmethod
    def _log_result(channel: str, action: str, result: dict) -> dict:
        """R10: notification failures must never be silent."""

        if not result.get("ok"):
            logger.error(
                "feishu %s failed channel=%s error=%s",
                action,
                channel,
                result.get("error") or result.get("response") or "unknown",
            )
        return result
