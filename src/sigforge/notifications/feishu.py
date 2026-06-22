from __future__ import annotations

import json
import os

import httpx

from sigforge.layer4_decision.reports.schema import AnalysisReport


class FeishuNotifier:
    """Push Markdown report to Feishu group bot webhook."""

    def __init__(self, webhook_url: str | None = None) -> None:
        self._url = webhook_url or os.getenv("LARK_WEBHOOK_URL", "") or os.getenv("FEISHU_WEBHOOK_URL", "")

    @property
    def configured(self) -> bool:
        return bool(self._url)

    def send_report(self, report: AnalysisReport, markdown: str) -> dict:
        if not self._url:
            return {"ok": False, "error": "LARK_WEBHOOK_URL not configured"}
        title = f"SigForge {report.symbol} — {report.core_conclusion.bias}"
        payload = {
            "msg_type": "interactive",
            "card": {
                "header": {
                    "title": {"tag": "plain_text", "content": title},
                    "template": "blue" if report.core_conclusion.bias == "bullish" else "red"
                    if report.core_conclusion.bias == "bearish"
                    else "grey",
                },
                "elements": [
                    {
                        "tag": "div",
                        "text": {
                            "tag": "lark_md",
                            "content": markdown[:4000],
                        },
                    }
                ],
            },
        }
        try:
            resp = httpx.post(self._url, json=payload, timeout=15.0)
            resp.raise_for_status()
            data = resp.json()
            return {"ok": data.get("code", 0) == 0, "response": data}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def send_text(self, text: str) -> dict:
        if not self._url:
            return {"ok": False, "error": "LARK_WEBHOOK_URL not configured"}
        payload = {"msg_type": "text", "content": {"text": text[:4000]}}
        try:
            resp = httpx.post(self._url, json=payload, timeout=15.0)
            resp.raise_for_status()
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
