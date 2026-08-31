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

    _attach_ledger_metrics(sf, registry)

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


def _attach_ledger_metrics(sf: Any, registry: CollectorRegistry) -> None:
    """C3: read-only EvaluationLedger projections (counts / latest IC-IR-decay / gap quality)."""
    from sigforge.observability.ledger_metrics import (
        execution_quality_stats,
        governance_ledger_counts,
        latest_validation_stats,
        ledger_kind_counts,
    )

    ledger = _safe(lambda: getattr(sf, "evaluation_ledger", None))
    if ledger is None:
        return
    counts = _safe(lambda: ledger_kind_counts(ledger, ("paper_alpha", "live_alpha", "alpha_validation")))
    if counts is None:
        return
    for name, value in counts.items():
        g = Gauge(f"sigforge_{name}_count", f"C3 ledger count for {name}", registry=registry)
        g.set(float(value))
    validation = _safe(lambda: latest_validation_stats(ledger))
    if validation is not None:
        for name, key in (
            ("sigforge_alpha_validation_ic_latest", "ic"),
            ("sigforge_alpha_validation_ir_latest", "ic_ir"),
            ("sigforge_alpha_validation_decay_days_latest", "decay_halflife_days"),
        ):
            value = validation.get(key)
            if value is not None:
                g = Gauge(name, f"C3 latest {key}", registry=registry)
                g.set(float(value))
    quality = _safe(lambda: execution_quality_stats(ledger))
    if quality is not None:
        g = Gauge("sigforge_execution_gap_count", "C3 execution-gap record count", registry=registry)
        g.set(float(quality.get("count") or 0))
        for name, key in (
            ("sigforge_execution_gap_mean_bps", "mean_gap_bps"),
            ("sigforge_execution_gap_p95_bps", "p95_gap_bps"),
        ):
            value = quality.get(key)
            if value is not None:
                g = Gauge(name, f"C3 execution gap {key}", registry=registry)
                g.set(float(value))
    governance = _safe(lambda: governance_ledger_counts(ledger))
    if governance is not None:
        for name, key in (
            ("sigforge_human_override_count", "human_override"),
            ("sigforge_alpha_learning_trigger_count", "alpha_learning_trigger"),
        ):
            g = Gauge(name, f"C3 ledger count {key}", registry=registry)
            g.set(float(governance.get(key) or 0))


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
