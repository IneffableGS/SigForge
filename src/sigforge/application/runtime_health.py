"""WP-02: Runtime heartbeat 鈥?observability only, never trading truth.

The heartbeat is a persisted observability artifact. It must never gate,
block, or mutate execution/risk/safety state.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

HEARTBEAT_SCHEMA_VERSION = 1
DEFAULT_HEARTBEAT_MAX_AGE_SEC = 30

_service_instance_id: str | None = None


def _process_instance_id() -> str:
    """Stable per-process service instance id (changes on restart)."""
    global _service_instance_id
    if _service_instance_id is None:
        _service_instance_id = uuid.uuid4().hex[:12]
    return _service_instance_id


def _process_started_at() -> str:
    """Real process creation time (matches the watchdog PID-reuse guard).

    The watchdog compares the heartbeat's started_at against the process
    create_time (psutil) with a 30s tolerance. Using ``now`` on every heartbeat
    write made the difference grow to the process uptime, so a healthy
    long-running service was misclassified as dead (WP-08F F-5 B2).
    """
    try:
        import psutil

        created = datetime.fromtimestamp(
            psutil.Process(os.getpid()).create_time(), tz=timezone.utc
        )
        return created.isoformat()
    except Exception:  # noqa: BLE001 - observability must never crash
        return datetime.now(timezone.utc).isoformat()


class HeartbeatPayload(BaseModel):
    service_instance_id: str
    pid: int
    started_at: str
    last_heartbeat_at: str
    uptime_sec: float
    profile_role: str
    runtime_mode: str
    git_revision: str
    process_status: str
    safety_state: str | None = None
    truth_status: bool | None = None
    pending_approval_count: int | None = None
    heartbeat_schema_version: int = HEARTBEAT_SCHEMA_VERSION
    binance_environment: str | None = None
    binance_endpoint: str | None = None
    credential_source: str | None = None
    credential_fingerprint: str | None = None

    def model_dump_json(self, **kwargs: Any) -> str:  # pragma: no cover - pydantic
        return super().model_dump_json(**kwargs)


def _git_revision() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=3,
        )
        return out.stdout.strip() or "unknown"
    except Exception:  # noqa: BLE001
        return "unknown"


def _safety_state(repo: Any) -> str | None:
    if repo is None:
        return None
    try:
        from sigforge.layer5_execution.safety.machine import SafetyStateMachine

        return str(SafetyStateMachine(repo).state.value)
    except Exception:  # noqa: BLE001
        return None


def _truth_status(repo: Any) -> bool | None:
    if repo is None:
        return None
    try:
        truth = repo.load_execution_truth_state()
        if truth is None:
            return None
        return bool(truth.get("truth_verified"))
    except Exception:  # noqa: BLE001
        return None


def _pending_approval_count(app: Any) -> int | None:
    pipeline = getattr(app, "pipeline", None)
    if pipeline is None:
        return None
    try:
        return len(pipeline.list_pending())
    except Exception:  # noqa: BLE001
        return None


def build_heartbeat_payload(
    app: Any,
    *,
    service_instance_id: str | None = None,
    process_status: str = "running",
) -> HeartbeatPayload:
    """Build a heartbeat snapshot from the running app (best-effort read-only)."""
    settings = getattr(app, "settings", None)
    repo = getattr(app, "repository", None)
    started = getattr(app.state, "started_at", None) if hasattr(app, "state") else None
    started_at = started or _process_started_at()
    try:
        started_dt = datetime.fromisoformat(started_at)
        if started_dt.tzinfo is None:
            started_dt = started_dt.replace(tzinfo=timezone.utc)
        uptime = max(0.0, (datetime.now(timezone.utc) - started_dt).total_seconds())
    except (ValueError, TypeError):
        uptime = 0.0

    profile_role = getattr(settings, "profile_role", "analysis")
    runtime_mode = getattr(app, "mode", "paper")
    binance_env = getattr(app, "binance_environment", None)
    binance_endpoint = None
    credential_source = None
    credential_fingerprint = None
    if binance_env is not None:
        from sigforge.core.config.binance_env import BinanceEnvironmentProfile

        profile = BinanceEnvironmentProfile.for_environment(binance_env)
        binance_endpoint = profile.endpoint
        env_settings = getattr(app, "env", None)
        if env_settings is not None and getattr(env_settings, "api_key", ""):
            from sigforge.core.secrets.provider import fingerprint_api_key

            credential_fingerprint = fingerprint_api_key(env_settings.api_key)
            # F-2: prefer the ACTUAL source recorded during credential
            # resolution; fall back to the profile's declared source only for
            # legacy callers that never resolved through the provider.
            credential_source = (
                getattr(env_settings, "credential_source", "")
                or profile.api_key_source
            )
    return HeartbeatPayload(
        service_instance_id=service_instance_id
        or getattr(app, "_service_instance_id", None)
        or _process_instance_id(),
        pid=os.getpid(),
        started_at=started_at,
        last_heartbeat_at=datetime.now(timezone.utc).isoformat(),
        uptime_sec=round(uptime, 1),
        profile_role=str(profile_role),
        runtime_mode=str(runtime_mode),
        git_revision=_git_revision(),
        process_status=process_status,
        safety_state=_safety_state(repo),
        truth_status=_truth_status(repo),
        pending_approval_count=_pending_approval_count(app),
        binance_environment=(
            binance_env.value if hasattr(binance_env, "value") else str(binance_env)
        )
        if binance_env is not None
        else None,
        binance_endpoint=binance_endpoint,
        credential_source=credential_source,
        credential_fingerprint=credential_fingerprint,
    )


def write_heartbeat(payload: HeartbeatPayload, path: str | Path) -> Path:
    """Atomically write the heartbeat JSON (observability only)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(payload.model_dump_json(), encoding="utf-8")
    tmp.replace(path)
    return path


def heartbeat_age_sec(payload: HeartbeatPayload) -> float:
    try:
        last = datetime.fromisoformat(payload.last_heartbeat_at)
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        return max(0.0, (datetime.now(timezone.utc) - last).total_seconds())
    except (ValueError, TypeError):
        return float("inf")


def heartbeat_is_fresh(payload: HeartbeatPayload, *, max_age_sec: int = DEFAULT_HEARTBEAT_MAX_AGE_SEC) -> bool:
    return heartbeat_age_sec(payload) <= max_age_sec


def heartbeat_is_blocked(payload: HeartbeatPayload) -> bool:
    """Blocked: Safety HALTED (case-insensitive) or trading profile with unverified truth."""
    safety = (payload.safety_state or "").strip().lower()
    if safety == "halted":
        return True
    if payload.profile_role == "trading" and payload.truth_status is not True:
        return True
    return False


def compute_health_status(
    payload: HeartbeatPayload,
    *,
    heartbeat_max_age_sec: int = DEFAULT_HEARTBEAT_MAX_AGE_SEC,
    now: float | None = None,
) -> str:
    """Return healthy / degraded / blocked.

    blocked: Safety HALTED, or trading profile with unverified truth.
    degraded: heartbeat stale or non-fatal dependency issue.
    healthy: process alive + heartbeat fresh + runtime initialized.
    """
    _ = now
    if heartbeat_is_blocked(payload):
        return "blocked"
    if not heartbeat_is_fresh(payload, max_age_sec=heartbeat_max_age_sec):
        return "degraded"
    return "healthy"
