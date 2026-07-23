"""Load ops notification settings from environment (soak-safe)."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class NotifyConfig:
    """Prefer Feishu application bot; webhook is optional fallback."""

    feishu_app_id: str = ""
    feishu_app_secret: str = ""
    feishu_receive_id: str = ""
    feishu_receive_id_type: str = "chat_id"
    feishu_webhook: str = ""
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_to: str = ""
    smtp_use_ssl: bool = True
    notify_on_pass: bool = True

    @property
    def feishu_app_enabled(self) -> bool:
        return bool(
            self.feishu_app_id.strip()
            and self.feishu_app_secret.strip()
            and self.feishu_receive_id.strip()
        )

    @property
    def feishu_webhook_enabled(self) -> bool:
        return bool(self.feishu_webhook.strip())

    @property
    def feishu_enabled(self) -> bool:
        return self.feishu_app_enabled or self.feishu_webhook_enabled

    @property
    def smtp_enabled(self) -> bool:
        return bool(
            self.smtp_host.strip()
            and self.smtp_user.strip()
            and self.smtp_password.strip()
            and self.smtp_to.strip()
        )


def load_notify_config() -> NotifyConfig:
    receive_id = (
        os.getenv("FEISHU_RECEIVE_ID", "").strip()
        or os.getenv("FEISHU_CHAT_ID", "").strip()
    )
    webhook = (
        os.getenv("SOAK_FEISHU_WEBHOOK", "").strip()
        or os.getenv("LARK_WEBHOOK_URL", "").strip()
        or os.getenv("FEISHU_WEBHOOK_URL", "").strip()
    )
    port_raw = os.getenv("SOAK_SMTP_PORT", "465").strip() or "465"
    use_ssl = os.getenv("SOAK_SMTP_SSL", "true").strip().lower() not in {"0", "false", "no"}
    notify_pass = os.getenv("SOAK_NOTIFY_ON_PASS", "true").strip().lower() not in {
        "0",
        "false",
        "no",
    }
    smtp_from = os.getenv("SOAK_SMTP_FROM", "").strip() or os.getenv("SOAK_SMTP_USER", "").strip()
    return NotifyConfig(
        feishu_app_id=os.getenv("FEISHU_APP_ID", "").strip(),
        feishu_app_secret=os.getenv("FEISHU_APP_SECRET", "").strip(),
        feishu_receive_id=receive_id,
        feishu_receive_id_type=os.getenv("FEISHU_RECEIVE_ID_TYPE", "chat_id").strip()
        or "chat_id",
        feishu_webhook=webhook,
        smtp_host=os.getenv("SOAK_SMTP_HOST", "").strip(),
        smtp_port=int(port_raw),
        smtp_user=os.getenv("SOAK_SMTP_USER", "").strip(),
        smtp_password=os.getenv("SOAK_SMTP_PASSWORD", "").strip(),
        smtp_from=smtp_from,
        smtp_to=os.getenv("SOAK_SMTP_TO", "").strip(),
        smtp_use_ssl=use_ssl,
        notify_on_pass=notify_pass,
    )
