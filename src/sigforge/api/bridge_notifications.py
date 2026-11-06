"""Notification settings / test / dispatch bridge (master contract, honest results).

* ``GET|POST /api/notifications/config`` -- master ``NotificationConfig``
  (``smtp`` / ``feishu`` / ``rules``) persisted as JSON at
  ``<data_dir>/notifications/config.json``. GET (and the POST echo) masks
  secrets: ``smtp.auth_pass`` and ``feishu.sign_secret`` -> ``********``,
  ``feishu.webhook_url`` -> ``scheme://host/abcd***wxyz``. A POST that sends a
  masked placeholder back keeps the stored secret (master semantics).
  ``rules.aggregation_window_minutes`` must be an integer in 1..1440 and
  ``smtp.port`` in 1..65535 (422 otherwise).
* ``POST /api/notifications/test`` / ``/dispatch`` -- through the single
  notification egress ``NotificationDispatcher`` (policy -> dedup -> delivery
  ledger) with the canonical ``FeishuChannelAdapter`` (Feishu application bot,
  configured by FEISHU_APP_ID / FEISHU_APP_SECRET / FEISHU_CHAT_ID). The real
  ``DispatchOutcome`` is returned; a policy/dedup suppression or delivery
  failure is reported as ``success: false``. The stored ``webhook_url`` is not a
  delivery path of the canonical dispatcher and is never posted to.
* E-mail: ``EmailChannelAdapter`` (SMTP, settings from the ``smtp`` section).
  ``/test`` with EMAIL only connects and logs in (nothing is sent: a test event
  would be P3 under the policy, which has no bypass); ``/dispatch`` sends
  through the dispatcher like Feishu, so the policy still decides delivery.

All POSTs require the API key (``api/auth.py`` guards /api writes).
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from sigforge.api.workspace import workspace_data_dir
from sigforge.notifications.adapters.email import SmtpSettings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["frontend-bridge-notifications"])

CONFIG_FILENAME = "config.json"
MASK = "********"
SEVERITY_HINT = {"INFO": "INFO", "NOTICE": "NOTICE", "WARNING": "WARNING", "CRITICAL": "CRITICAL", "EMERGENCY": "CRITICAL"}


class FeishuSettings(BaseModel):
    model_config = ConfigDict(extra="ignore")

    enabled: bool = False
    webhook_url: str = ""
    sign_secret: str = ""


class RuleSettings(BaseModel):
    model_config = ConfigDict(extra="ignore")

    aggregate_5m_window: bool = True
    aggregation_window_minutes: int = Field(default=5, ge=1, le=1440, strict=True)
    notify_on_kill_switch: bool = True
    notify_on_gate_violation: bool = True
    notify_on_execution: bool = True
    notify_on_model_falsification: bool = True
    notify_daily_summary: bool = False


SECTIONS: dict[str, type[BaseModel]] = {"smtp": SmtpSettings, "feishu": FeishuSettings, "rules": RuleSettings}


def config_path(data_dir: Path | str) -> Path:
    from sigforge.notifications.dedup import notifications_dir

    return notifications_dir(data_dir) / CONFIG_FILENAME


def load_config(path: Path) -> tuple[dict[str, Any], bool]:
    """(validated config, persisted?) -- defaults when no file exists yet."""
    stored: dict[str, Any] = {}
    persisted = path.is_file()
    if persisted:
        raw = json.loads(path.read_text(encoding="utf-8"))
        stored = raw if isinstance(raw, dict) else {}
    config = {name: model(**(stored.get(name) or {})).model_dump() for name, model in SECTIONS.items()}
    config["last_updated_utc"] = stored.get("last_updated_utc")
    return config, persisted


def mask_url(url: str) -> str:
    if not url:
        return ""
    parts = urlsplit(url)
    path = parts.path
    masked = f"{path[:4]}***{path[-4:]}" if len(path) > 8 else "***"
    if parts.scheme and parts.netloc:
        return f"{parts.scheme}://{parts.netloc}{masked}"
    return f"{url[:4]}***{url[-4:]}" if len(url) > 8 else "***"


def masked(config: dict[str, Any]) -> dict[str, Any]:
    out = json.loads(json.dumps(config))
    out["smtp"]["auth_pass"] = MASK if config["smtp"]["auth_pass"] else ""
    out["feishu"]["webhook_url"] = mask_url(config["feishu"]["webhook_url"])
    out["feishu"]["sign_secret"] = MASK if config["feishu"]["sign_secret"] else ""
    return out


def merge_update(current: dict[str, Any], update: dict[str, Any]) -> dict[str, Any]:
    """Section-wise merge; masked placeholders keep the stored secret. Raises ValidationError."""
    merged = {name: dict(current[name]) for name in SECTIONS}
    for name, model in SECTIONS.items():
        incoming = update.get(name)
        if not isinstance(incoming, dict):
            continue
        section = {**merged[name], **incoming}
        if name == "smtp" and (not incoming.get("auth_pass") or incoming.get("auth_pass") == MASK):
            section["auth_pass"] = current["smtp"]["auth_pass"]
        if name == "feishu":
            url = incoming.get("webhook_url")
            if not url or "***" in str(url):
                section["webhook_url"] = current["feishu"]["webhook_url"]
            if not incoming.get("sign_secret") or incoming.get("sign_secret") == MASK:
                section["sign_secret"] = current["feishu"]["sign_secret"]
        merged[name] = model(**section).model_dump()
    merged["last_updated_utc"] = datetime.now(timezone.utc).isoformat()
    return merged


def _feishu_adapter() -> Any:
    """The canonical Feishu channel adapter (application bot from env)."""
    from sigforge.notifications.adapters.feishu import FeishuChannelAdapter

    return FeishuChannelAdapter()


def _dispatcher(data_dir: Path, adapter: Any) -> Any:
    from sigforge.notifications.dispatcher import NotificationDispatcher

    return NotificationDispatcher.for_data_dir(data_dir, channels={adapter.name: adapter})


def _channel_status(adapter: Any | None, error: str | None = None) -> dict[str, Any]:
    return {
        "adapter": "FeishuChannelAdapter (Feishu application bot)",
        "configured": bool(getattr(adapter, "configured", False)) if adapter is not None else False,
        "configured_by": "FEISHU_APP_ID / FEISHU_APP_SECRET / FEISHU_CHAT_ID",
        "webhook_delivery": False,
        "note": "the stored webhook_url is kept for reference; the canonical dispatcher does not post to it",
        **({"error": error} if error else {}),
    }


def _data_dir(request: Request) -> Path:
    # the dispatcher of the scheduled jobs reads and writes the workspace, not the runtime store
    return workspace_data_dir(request) or Path("data")


def _response(config: dict[str, Any], *, persisted: bool, path: Path) -> dict[str, Any]:
    try:
        adapter, error = _feishu_adapter(), None
    except Exception as exc:  # noqa: BLE001 - status only
        adapter, error = None, str(exc)
    return {
        **masked(config),
        "email_supported": True,
        "email_channel": {"adapter": "EmailChannelAdapter (SMTP)", "configured": SmtpSettings(**config["smtp"]).configured},
        "feishu_channel": _channel_status(adapter, error),
        "rules_applied_by_dispatcher": False,
        "persisted": persisted,
        "source": "notification-config-file" if persisted else "notification-config:defaults",
    }


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"success": False, "error": message})


@router.get("/notifications/history")
async def bridge_notifications_history(
    request: Request,
    limit: int = Query(300, ge=1, le=5000),
    priority: str | None = Query(None, pattern="^P[0-3]$"),
) -> dict[str, Any]:
    """Every evaluated notification event, newest first (``notifications/events.jsonl``; CHG-2026-11-021).

    Delivered and suppressed events alike, with the policy's priority and reason. Read-only.
    """
    from collections import Counter

    from sigforge.notifications.dedup import notifications_dir
    from sigforge.notifications.journal import JOURNAL_FILENAME, NotificationJournal

    rows = NotificationJournal(notifications_dir(_data_dir(request)) / JOURNAL_FILENAME).read()
    counts = dict(sorted(Counter(str(r.get("human_priority")) for r in rows).items()))
    selected = [r for r in reversed(rows) if priority is None or r.get("human_priority") == priority]
    return {"events": selected[:limit], "counts": counts, "total": len(rows),
            "source": f"notifications/{JOURNAL_FILENAME}"}


@router.get("/notifications/config")
async def bridge_notifications_config(request: Request) -> Any:
    path = config_path(_data_dir(request))
    try:
        config, persisted = load_config(path)
    except (ValueError, ValidationError) as exc:
        return _error(500, f"NOTIFICATION_CONFIG_UNREADABLE: {exc}")
    return _response(config, persisted=persisted, path=path)


@router.post("/notifications/config")
async def bridge_notifications_config_update(request: Request, body: dict[str, Any]) -> Any:
    path = config_path(_data_dir(request))
    try:
        current, _ = load_config(path)
    except (ValueError, ValidationError) as exc:
        return _error(500, f"NOTIFICATION_CONFIG_UNREADABLE: {exc}")
    try:
        updated = merge_update(current, body)
    except ValidationError as exc:
        details = "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors())
        return _error(422, f"NOTIFICATION_CONFIG_INVALID: {details}")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(updated, indent=2, sort_keys=True), encoding="utf-8")
    tmp.replace(path)
    return _response(updated, persisted=True, path=path)


def _event(*, event_type: str, entity_id: str, state: str, severity: str | None,
           title: str, message: str, evidence_ref: str | None, metadata: dict[str, Any]) -> Any:
    from sigforge.notifications.event import NotificationEvent

    return NotificationEvent(
        event_type=event_type,
        entity="notification_api",
        entity_id=entity_id,
        state=state,
        source="api",
        observed_at_utc=datetime.now(timezone.utc),
        severity_hint=severity,
        evidence_ref=evidence_ref,
        payload={"title": title, "body": message, **metadata},
    )


def _feishu_result(outcome: Any) -> dict[str, Any]:
    error = outcome.error
    if outcome.suppressed:
        error = f"SUPPRESSED: {outcome.suppressed}"
    return {
        "channel": "FEISHU",
        "success": bool(outcome.delivered),
        "target": "feishu_app",
        "delivered_at_utc": datetime.now(timezone.utc).isoformat() if outcome.delivered else None,
        "message_id": outcome.idempotency_key,
        "error": error,
        "dispatch": outcome.to_dict(),
    }


def _email_adapter(config: dict[str, Any]) -> Any:
    from sigforge.notifications.adapters.email import EmailChannelAdapter

    return EmailChannelAdapter(SmtpSettings(**config["smtp"]))


def _email_result(outcome: Any) -> dict[str, Any]:
    error = outcome.error
    if outcome.suppressed:
        error = f"SUPPRESSED: {outcome.suppressed}"
    return {
        "channel": "EMAIL",
        "success": bool(outcome.delivered),
        "supported": True,
        "target": "smtp",
        "delivered_at_utc": datetime.now(timezone.utc).isoformat() if outcome.delivered else None,
        "message_id": outcome.idempotency_key,
        "error": error,
        "dispatch": outcome.to_dict(),
    }


@router.post("/notifications/test")
async def bridge_notifications_test(request: Request, body: dict[str, Any]) -> Any:
    channel = str(body.get("channel") or "").upper()
    if channel == "EMAIL":
        try:
            config, _ = load_config(config_path(_data_dir(request)))
        except (ValueError, ValidationError) as exc:
            return _error(500, f"NOTIFICATION_CONFIG_UNREADABLE: {exc}")
        check = await run_in_threadpool(_email_adapter(config).check_connection)
        return {"channel": "EMAIL", "supported": True, "success": bool(check["ok"]), "target": "smtp",
                "check": "connect_and_login_only", "message_sent": False, "error": check.get("error")}
    if channel != "FEISHU":
        return _error(422, f"UNKNOWN_CHANNEL: {channel or '<missing>'} (expected FEISHU or EMAIL)")
    data_dir = _data_dir(request)

    def _run() -> dict[str, Any]:
        adapter = _feishu_adapter()
        event = _event(
            event_type="notification_channel_test",
            entity_id="feishu",
            state="channel_test",
            severity="INFO",
            title="SigForge notification channel test",
            message="Channel diagnostic sent from the settings page.",
            evidence_ref=None,
            metadata={},
        )
        return _feishu_result(_dispatcher(data_dir, adapter).dispatch(event, channel=adapter.name))

    try:
        return await run_in_threadpool(_run)
    except Exception as exc:  # noqa: BLE001 - delivery problems are reported, never raised as success
        return {"channel": "FEISHU", "success": False, "target": "feishu_app", "error": f"{type(exc).__name__}: {exc}"}


@router.post("/notifications/dispatch")
async def bridge_notifications_dispatch(request: Request, body: dict[str, Any]) -> Any:
    title, message = body.get("title"), body.get("message")
    if not isinstance(title, str) or not title.strip() or not isinstance(message, str) or not message.strip():
        return _error(422, "title and message (non-empty strings) are required")
    severity = str(body.get("severity") or "INFO").upper()
    if severity not in SEVERITY_HINT:
        return _error(422, f"UNKNOWN_SEVERITY: {severity} (expected one of {sorted(SEVERITY_HINT)})")
    metadata = body.get("metadata") if isinstance(body.get("metadata"), dict) else {}
    data_dir = _data_dir(request)
    try:
        config, _ = load_config(config_path(data_dir))
    except (ValueError, ValidationError) as exc:
        return _error(500, f"NOTIFICATION_CONFIG_UNREADABLE: {exc}")

    def _run() -> dict[str, Any]:
        results: list[dict[str, Any]] = []
        aggregated = False
        if config["feishu"]["enabled"]:
            adapter = _feishu_adapter()
            event = _event(
                event_type=f"api_alert.{str(body.get('category') or 'SYSTEM').lower()}",
                entity_id=str(body.get("entity_id") or title.strip()),
                state=str(body.get("state") or "alert"),
                severity=SEVERITY_HINT[severity],
                title=title.strip(),
                message=message,
                evidence_ref=body.get("evidence_ref") if isinstance(body.get("evidence_ref"), str) else None,
                metadata=metadata,
            )
            outcome = _dispatcher(data_dir, adapter).dispatch(event, channel=adapter.name)
            aggregated = bool(outcome.suppressed and outcome.suppressed.startswith("dedup:"))
            results.append(_feishu_result(outcome))
        if config["smtp"]["enabled"]:
            adapter = _email_adapter(config)
            event = _event(
                event_type=f"api_alert.{str(body.get('category') or 'SYSTEM').lower()}",
                entity_id=str(body.get("entity_id") or title.strip()),
                state=str(body.get("state") or "alert"),
                severity=SEVERITY_HINT[severity],
                title=title.strip(),
                message=message,
                evidence_ref=body.get("evidence_ref") if isinstance(body.get("evidence_ref"), str) else None,
                metadata=metadata,
            )
            outcome = _dispatcher(data_dir, adapter).dispatch(event, channel=adapter.name)
            aggregated = aggregated or bool(outcome.suppressed and outcome.suppressed.startswith("dedup:"))
            results.append(_email_result(outcome))
        return {
            "aggregated": aggregated,
            "results": results,
            "dispatched": bool(results),
            **({} if results else {"reason": "no channel enabled in the notification config"}),
        }

    try:
        return await run_in_threadpool(_run)
    except ValueError as exc:  # NotificationEvent contract violation
        return _error(422, f"NOTIFICATION_EVENT_INVALID: {exc}")
    except Exception as exc:  # noqa: BLE001
        return _error(500, f"NOTIFICATION_DISPATCH_FAILED: {type(exc).__name__}: {exc}")
