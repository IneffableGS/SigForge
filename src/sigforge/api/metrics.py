"""Prometheus /metrics renderer (P1-1).

Purely observational: renders current SigForge runtime state in Prometheus
text exposition format. NEVER mutates trading/truth/safety state. Reads the
persisted execution-truth snapshot and the heartbeat payload at scrape time,
tolerating missing/partial state (metrics degrade, never raise).
"""

from __future__ import annotations

from typing import Any

from prometheus_client import CollectorRegistry, Gauge, Info, generate_latest


def _safe(call: Any, default: Any = None) -> Any:
    try:
        return call()
    except Exception:  # noqa: BLE001 - observability must never break /health
        return default


def render_metrics_prometheus(sf: Any) -> bytes:
    """Render runtime state as Prometheus text (read-only)."""

    registry = CollectorRegistry()

    truth = _safe(lambda: sf.repository.load_execution_truth_state() or {}) or {}
    heartbeat = _safe(lambda: _build_heartbeat_payload(sf))

    g_truth = Gauge(
        "sigforge_truth_verified",
        "1 when execution truth is verified, else 0",
        registry=registry,
    )
    g_truth.set(1 if truth.get("truth_verified") is True else 0)

    g_blocked = Gauge(
        "sigforge_opens_blocked",
        "1 when opens are blocked by the truth/safety gate, else 0",
        registry=registry,
    )
    g_blocked.set(1 if truth.get("opens_blocked") else 0)

    g_synced = Gauge(
        "sigforge_recovery_synced",
        "1 when recovery_state is synced, else 0",
        registry=registry,
    )
    g_synced.set(1 if truth.get("recovery_state") == "synced" else 0)

    g_sev1 = Gauge(
        "sigforge_sev1_count",
        "Number of SEV-1 execution-truth reconciliation findings",
        registry=registry,
    )
    g_sev1.set(int(truth.get("sev1_count") or 0))

    g_pending = Gauge(
        "sigforge_pending_approvals",
        "Number of pending (unconfirmed) approvals",
        registry=registry,
    )
    pending = _safe(lambda: _pending_count(sf), default=0) or 0
    g_pending.set(int(pending))

    g_hb_age = Gauge(
        "sigforge_heartbeat_age_sec",
        "Heartbeat age in seconds",
        registry=registry,
    )
    hb_age = _safe(lambda: heartbeat.heartbeat_age_sec, default=None)
    g_hb_age.set(float(hb_age) if hb_age is not None else -1.0)

    g_uptime = Gauge(
        "sigforge_process_uptime_sec",
        "Runtime process uptime in seconds",
        registry=registry,
    )
    uptime = _safe(lambda: heartbeat.uptime_sec, default=None)
    g_uptime.set(float(uptime) if uptime is not None else -1.0)

    info = Info(
        "sigforge_runtime",
        "SigForge runtime identity (labels only, no secrets)",
        registry=registry,
    )
    info.info(
        {
            "environment": str(
                _safe(lambda: heartbeat.binance_environment, default="unknown")
                or "unknown"
            ),
            "instance": str(
                _safe(lambda: heartbeat.service_instance_id, default="unknown")
                or "unknown"
            ),
            "phase": str(
                _safe(lambda: heartbeat.runtime_mode, default="unknown")
                or "unknown"
            ),
            "recovery_state": str(truth.get("recovery_state") or "unknown"),
            "safety_state": str(
                _safe(lambda: heartbeat.safety_state, default="unknown") or "unknown"
            ),
        }
    )

    return generate_latest(registry)


def _build_heartbeat_payload(sf: Any) -> Any:
    from sigforge.application.runtime_health import build_heartbeat_payload

    return build_heartbeat_payload(sf)


def _pending_count(sf: Any) -> int:
    manager = getattr(getattr(sf, "pipeline", None), "approval_manager", None)
    if manager is None:
        return 0
    try:
        return len(manager.list_pending())
    except Exception:  # noqa: BLE001
        return 0
