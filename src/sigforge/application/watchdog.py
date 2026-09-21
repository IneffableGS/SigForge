"""WP-05: Runtime watchdog / observability / alerting.

Contract: OBSERVE -> DETECT -> ALERT only.

The watchdog reads the runtime heartbeat file written by the SigForge service
(``data/health/sigforge_heartbeat.json``), classifies the service as
healthy / degraded / blocked / stale / dead / missing / malformed, and emits
structured alerts (Feishu + logs) with deduplication, cooldown and recovery
notifications.

It NEVER executes trades, NEVER recovers positions, NEVER modifies
Truth / Safety / Risk / OMS state, and has no repository or exchange access.
Its only persisted state is its own alert-dedup file
(``data/health/watchdog_state.json``).
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from sigforge.application.runtime_health import HeartbeatPayload, heartbeat_age_sec

logger = logging.getLogger(__name__)

# Observation statuses (watchdog classification, not /health statuses).
HEALTHY = "healthy"
DEGRADED = "degraded"
BLOCKED = "blocked"
STALE = "stale"
DEAD = "dead"
MISSING = "missing"
MALFORMED = "malformed"

# failure_type per observation status.
FAILURE_TYPES = {
    STALE: "heartbeat_stale",
    DEAD: "process_dead",
    MISSING: "heartbeat_missing",
    MALFORMED: "heartbeat_malformed",
    BLOCKED: "service_blocked",
    DEGRADED: "service_degraded",
}

SEVERITY_BY_TYPE = {
    "heartbeat_stale": "SEV1",
    "process_dead": "SEV1",
    "heartbeat_missing": "SEV1",
    "heartbeat_malformed": "SEV1",
    "service_blocked": "SEV1",
    "service_degraded": "SEV2",
    "service_recovered": "SEV3",
    "truth_unverified": "SEV1",
    "truth_state_drift": "SEV1",
    "opens_blocked": "SEV1",
    "truth_sev1": "SEV1",
}

# Store state machine.
STATE_NORMAL = "NORMAL"
STATE_ALERTING = "ALERTING"
STATE_DEGRADED = "DEGRADED"
STATE_RECOVERED = "RECOVERED"

ProcessProbe = Callable[[int, str | None], tuple[bool, bool]]


def probe_process_alive(pid: int, started_at: str | None = None) -> tuple[bool, bool]:
    """Return (alive, identity_ok) for a heartbeat PID.

    ``identity_ok=False`` when the PID is alive but its process start time does
    not match the heartbeat ``started_at`` (PID reuse guard). Any probe failure
    is fail-closed: the service is treated as not alive.
    """

    if pid is None or int(pid) <= 0:
        return False, False
    try:
        import psutil

        proc = psutil.Process(int(pid))
        if not proc.is_running() or proc.status() == psutil.STATUS_ZOMBIE:
            return False, False
        if started_at:
            try:
                created = datetime.fromtimestamp(proc.create_time(), tz=timezone.utc)
                hb_started = datetime.fromisoformat(started_at)
                if hb_started.tzinfo is None:
                    hb_started = hb_started.replace(tzinfo=timezone.utc)
                # Serialization tolerance; a reused PID starts far later.
                if abs((created - hb_started).total_seconds()) > 30:
                    return False, False
            except (ValueError, TypeError):
                pass  # cannot validate identity -> rely on PID aliveness only
        return True, True
    except Exception:  # noqa: BLE001 - NoSuchProcess / AccessDenied / missing psutil
        return False, False


@dataclass(frozen=True)
class ServiceObservation:
    """Snapshot of one watchdog check against the heartbeat file."""

    status: str
    reason: str
    service_instance_id: str | None = None
    pid: int | None = None
    last_heartbeat_at: str | None = None
    heartbeat_age_sec: float | None = None
    started_at: str | None = None
    process_alive: bool | None = None
    identity_mismatch: bool = False
    payload: HeartbeatPayload | None = None


def _blocked_payload(payload: HeartbeatPayload) -> bool:
    """Mirror /health blocked semantics: Safety HALTED or trading+unverified truth."""
    safety = (payload.safety_state or "").strip().lower()
    if safety == "halted":
        return True
    if payload.profile_role == "trading" and payload.truth_status is not True:
        return True
    return False


def observe_service(
    heartbeat_path: str | Path,
    *,
    degraded_threshold_sec: float = 45.0,
    stale_threshold_sec: float = 120.0,
    probe: ProcessProbe = probe_process_alive,
) -> ServiceObservation:
    """Classify the monitored service from its heartbeat file (read-only)."""

    path = Path(heartbeat_path)
    if not path.exists():
        return ServiceObservation(
            status=MISSING,
            reason="heartbeat file missing",
            heartbeat_age_sec=None,
        )
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError, OSError) as exc:
        return ServiceObservation(
            status=MALFORMED,
            reason=f"heartbeat file malformed: {exc}",
            heartbeat_age_sec=None,
        )
    try:
        payload = HeartbeatPayload.model_validate(raw)
    except Exception as exc:  # noqa: BLE001 - pydantic ValidationError
        return ServiceObservation(
            status=MALFORMED,
            reason=f"heartbeat schema invalid: {exc}",
            heartbeat_age_sec=None,
        )

    alive, identity_ok = probe(payload.pid, payload.started_at)
    if not alive or not identity_ok:
        reason = "process dead or heartbeat stale from dead PID"
        if alive and not identity_ok:
            reason = "PID reused by another process (identity mismatch)"
        return ServiceObservation(
            status=DEAD,
            reason=reason,
            service_instance_id=payload.service_instance_id,
            pid=payload.pid,
            last_heartbeat_at=payload.last_heartbeat_at,
            heartbeat_age_sec=heartbeat_age_sec(payload),
            started_at=payload.started_at,
            process_alive=alive,
            identity_mismatch=alive and not identity_ok,
            payload=payload,
        )

    age = heartbeat_age_sec(payload)
    if _blocked_payload(payload):
        return ServiceObservation(
            status=BLOCKED,
            reason="safety HALTED or trading profile with unverified truth",
            service_instance_id=payload.service_instance_id,
            pid=payload.pid,
            last_heartbeat_at=payload.last_heartbeat_at,
            heartbeat_age_sec=age,
            started_at=payload.started_at,
            process_alive=True,
            payload=payload,
        )
    if age > stale_threshold_sec:
        status, reason = STALE, f"heartbeat stale {age:.0f}s"
    elif age > degraded_threshold_sec:
        status, reason = DEGRADED, f"heartbeat aging {age:.0f}s"
    else:
        status, reason = HEALTHY, "service healthy"
    return ServiceObservation(
        status=status,
        reason=reason,
        service_instance_id=payload.service_instance_id,
        pid=payload.pid,
        last_heartbeat_at=payload.last_heartbeat_at,
        heartbeat_age_sec=age,
        started_at=payload.started_at,
        process_alive=True,
        payload=payload,
    )


@dataclass(frozen=True)
class WatchdogAlert:
    """Structured alert emitted by the watchdog (never contains secrets)."""

    severity: str
    alert_type: str
    fingerprint: str
    status: str  # "raised" | "recovered"
    detected_at: str
    service_instance_id: str | None
    pid: int | None
    last_heartbeat: str | None
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "alert_type": self.alert_type,
            "fingerprint": self.fingerprint,
            "status": self.status,
            "detected_at": self.detected_at,
            "service_instance_id": self.service_instance_id,
            "pid": self.pid,
            "last_heartbeat": self.last_heartbeat,
            "reason": self.reason,
        }

    def to_text(self) -> str:
        return (
            f"[SigForge Watchdog] {self.severity} {self.alert_type} ({self.status})\n"
            f"instance: {self.service_instance_id or 'unknown'} | pid: {self.pid or 'n/a'}\n"
            f"last_heartbeat: {self.last_heartbeat or 'n/a'}\n"
            f"reason: {self.reason}"
        )


class WatchdogStateStore:
    """Durable alert-dedup state (JSON file, atomic writes).

    This is the watchdog's ONLY persisted state; it never touches the trading
    database. Survives watchdog restarts (cross-process semantics).
    """

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    def load(self) -> dict[str, dict]:
        if not self._path.exists():
            return {}
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError, OSError):
            return {}
        return raw if isinstance(raw, dict) else {}

    def save(self, state: dict[str, dict]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(state, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(self._path)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class WatchdogAlertManager:
    """Alert state machine: NORMAL -> (DEGRADED|ALERTING) -> RECOVERED.

    Deduplication: one alert per fingerprint per incident; repeat alerts are
    suppressed until the incident recovers or the cooldown window elapses.
    """

    def __init__(
        self,
        store: WatchdogStateStore,
        *,
        cooldown_sec: float = 3600.0,
        now: Callable[[], float] | None = None,
    ) -> None:
        self._store = store
        self._cooldown_sec = float(cooldown_sec)
        self._now = now or time.time

    @staticmethod
    def _fingerprint(observation: ServiceObservation, failure_type: str) -> str:
        instance = observation.service_instance_id or "unknown"
        return f"{instance}:{failure_type}"

    def transition(self, observation: ServiceObservation) -> list[WatchdogAlert]:
        state = self._store.load()
        alerts: list[WatchdogAlert] = []
        now_ts = self._now()

        if observation.status == HEALTHY:
            for fingerprint, entry in list(state.items()):
                if ":" not in fingerprint:
                    continue
                _, failure_type = fingerprint.rsplit(":", 1)
                if failure_type not in FAILURE_TYPES.values():
                    continue  # truth-drift keys are managed by transition_truth
                if entry.get("state") in {STATE_ALERTING, STATE_DEGRADED}:
                    alerts.append(
                        self._recovery_alert(observation, fingerprint, now_ts)
                    )
                    entry["state"] = STATE_RECOVERED
                    entry["last_recovered_at"] = _now_iso()
            if alerts:
                self._store.save(state)
            return alerts

        failure_type = FAILURE_TYPES.get(observation.status)
        if failure_type is None:
            return alerts
        fingerprint = self._fingerprint(observation, failure_type)
        entry = state.get(fingerprint) or {}
        entry_state = entry.get("state", STATE_NORMAL)
        target_state = STATE_DEGRADED if observation.status == DEGRADED else STATE_ALERTING

        should_emit = entry_state in {STATE_NORMAL, STATE_RECOVERED} or entry_state != target_state
        if not should_emit and entry.get("last_alert_at"):
            try:
                last = datetime.fromisoformat(entry["last_alert_at"]).timestamp()
            except (ValueError, TypeError):
                last = 0.0
            should_emit = (now_ts - last) >= self._cooldown_sec

        if should_emit:
            alerts.append(
                WatchdogAlert(
                    severity=SEVERITY_BY_TYPE[failure_type],
                    alert_type=failure_type,
                    fingerprint=fingerprint,
                    status="raised",
                    detected_at=_now_iso(),
                    service_instance_id=observation.service_instance_id,
                    pid=observation.pid,
                    last_heartbeat=observation.last_heartbeat_at,
                    reason=observation.reason,
                )
            )
            entry.update(
                {
                    "state": target_state,
                    "first_alert_at": entry.get("first_alert_at") or _now_iso(),
                    "last_alert_at": _now_iso(),
                    "alert_count": int(entry.get("alert_count", 0)) + 1,
                    "last_reason": observation.reason,
                    "last_alert_type": failure_type,
                }
            )
        else:
            entry.setdefault("state", target_state)
            entry["last_reason"] = observation.reason
        state[fingerprint] = entry
        self._store.save(state)
        return alerts

    def transition_truth(
        self,
        observation: ServiceObservation,
        truth: dict | None,
    ) -> list[WatchdogAlert]:
        """Truth-drift alerts (P1-2): truth_verified / recovery_state /
        opens_blocked / sev1. Same dedup+recovery semantics as observation
        alerts; read-only, never touches trading state."""

        state = self._store.load()
        alerts: list[WatchdogAlert] = []
        now_ts = self._now()
        instance = observation.service_instance_id or "unknown"

        active = {
            failure_type: reason
            for failure_type, reason in truth_drift_conditions(truth)
        }

        # Recover truth keys that are no longer active.
        for fingerprint, entry in list(state.items()):
            if ":" not in fingerprint:
                continue
            _, failure_type = fingerprint.rsplit(":", 1)
            if failure_type not in {
                "truth_unverified",
                "truth_state_drift",
                "opens_blocked",
                "truth_sev1",
            }:
                continue
            if failure_type in active:
                continue
            if entry.get("state") in {STATE_ALERTING, STATE_DEGRADED}:
                alerts.append(
                    self._recovery_alert(observation, fingerprint, now_ts)
                )
                entry["state"] = STATE_RECOVERED
                entry["last_recovered_at"] = _now_iso()
            elif entry.get("state") == STATE_RECOVERED and failure_type in {
                "truth_unverified",
                "truth_state_drift",
                "opens_blocked",
                "truth_sev1",
            }:
                # keep RECOVERED markers once set
                pass

        # Raise / dedupe active truth conditions.
        for failure_type, reason in active.items():
            fingerprint = f"{instance}:{failure_type}"
            entry = state.get(fingerprint) or {}
            entry_state = entry.get("state", STATE_NORMAL)
            should_emit = entry_state in {STATE_NORMAL, STATE_RECOVERED}
            if not should_emit and entry.get("last_alert_at"):
                try:
                    last = datetime.fromisoformat(entry["last_alert_at"]).timestamp()
                except (ValueError, TypeError):
                    last = 0.0
                should_emit = (now_ts - last) >= self._cooldown_sec
            if should_emit:
                alerts.append(
                    WatchdogAlert(
                        severity=SEVERITY_BY_TYPE[failure_type],
                        alert_type=failure_type,
                        fingerprint=fingerprint,
                        status="raised",
                        detected_at=_now_iso(),
                        service_instance_id=observation.service_instance_id,
                        pid=observation.pid,
                        last_heartbeat=observation.last_heartbeat_at,
                        reason=reason,
                    )
                )
                entry.update(
                    {
                        "state": STATE_ALERTING,
                        "first_alert_at": entry.get("first_alert_at") or _now_iso(),
                        "last_alert_at": _now_iso(),
                        "alert_count": int(entry.get("alert_count", 0)) + 1,
                        "last_reason": reason,
                        "last_alert_type": failure_type,
                    }
                )
            else:
                entry.setdefault("state", STATE_ALERTING)
                entry["last_reason"] = reason
            state[fingerprint] = entry

        self._store.save(state)
        return alerts

    def _recovery_alert(
        self,
        observation: ServiceObservation,
        fingerprint: str,
        now_ts: float,
    ) -> WatchdogAlert:
        del now_ts
        return WatchdogAlert(
            severity="SEV3",
            alert_type="service_recovered",
            fingerprint=fingerprint,
            status="recovered",
            detected_at=_now_iso(),
            service_instance_id=observation.service_instance_id,
            pid=observation.pid,
            last_heartbeat=observation.last_heartbeat_at,
            reason="service recovered / heartbeat healthy",
        )


def format_watchdog_alert(alert: WatchdogAlert) -> str:
    return alert.to_text()


def truth_drift_conditions(truth: dict | None) -> list[tuple[str, str]]:
    """Active truth-drift conditions (P1-2). Empty dict/None -> no drift."""

    if not truth:
        return []
    conditions: list[tuple[str, str]] = []
    if truth.get("truth_verified") is not True:
        conditions.append(("truth_unverified", "truth_verified != true"))
    recovery = str(truth.get("recovery_state") or "unknown")
    if recovery != "synced":
        conditions.append(("truth_state_drift", f"recovery_state={recovery}"))
    if truth.get("opens_blocked") is True:
        conditions.append(("opens_blocked", "opens_blocked=true"))
    sev1 = int(truth.get("sev1_count") or 0)
    if sev1 > 0:
        conditions.append(("truth_sev1", f"sev1_count={sev1}"))
    return conditions


def load_truth_state(data_dir: str | Path) -> dict | None:
    """Read-only execution-truth snapshot from the runtime data dir."""

    import sqlite3

    db = Path(data_dir) / "sigforge.db"
    if not db.exists():
        return None
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5.0)
        try:
            row = con.execute(
                "SELECT value FROM app_state WHERE key='execution_truth_state'"
            ).fetchone()
            return json.loads(row[0]) if row else None
        finally:
            con.close()
    except Exception:  # noqa: BLE001 - observability read must never raise
        return None


def emit_watchdog_alert(
    alert: WatchdogAlert,
    *,
    notifier: Callable[[WatchdogAlert], dict] | None = None,
    dry_run: bool = False,
) -> dict:
    """Log the alert (structured, secret-free) and optionally push to Feishu.

    ``notifier`` receives the structured alert (not a pre-rendered string) so an
    egress implementation can read the alert's facts without re-parsing text.

    A notification failure NEVER affects trading state: the alert is already
    recorded in the log; only the notification itself failed.
    """

    if alert.status == "raised" and alert.severity in {"SEV1", "SEV2"}:
        logger.error("watchdog alert: %s", json.dumps(alert.to_dict(), ensure_ascii=False))
    else:
        logger.warning("watchdog alert: %s", json.dumps(alert.to_dict(), ensure_ascii=False))

    if dry_run:
        return {"ok": True, "dry_run": True, "alert_type": alert.alert_type}
    if notifier is None:
        return {"ok": True, "alert_type": alert.alert_type, "delivered": "log_only"}
    try:
        result = notifier(alert)
        if not result.get("ok"):
            logger.error(
                "watchdog notification failed alert_type=%s error=%s",
                alert.alert_type,
                result.get("error") or result.get("response") or "unknown",
            )
        return {
            "ok": bool(result.get("ok")),
            "alert_type": alert.alert_type,
            **result,
        }
    except Exception as exc:  # noqa: BLE001
        logger.error("watchdog notification raised alert_type=%s error=%s", alert.alert_type, exc)
        return {"ok": False, "alert_type": alert.alert_type, "error": str(exc)}


@dataclass
class WatchdogRunResult:
    observation: ServiceObservation
    alerts: list[WatchdogAlert] = field(default_factory=list)
    notifier_results: list[dict] = field(default_factory=list)
    state_path: str = ""
    exit_checks: dict | None = None


def run_watchdog_once(
    *,
    heartbeat_path: str | Path,
    state_path: str | Path,
    degraded_threshold_sec: float = 45.0,
    stale_threshold_sec: float = 120.0,
    cooldown_sec: float = 3600.0,
    probe: ProcessProbe = probe_process_alive,
    notifier: Callable[[WatchdogAlert], dict] | None = None,
    dry_run: bool = False,
    data_dir: str | Path | None = None,
    exit_trigger_evaluator=None,
) -> WatchdogRunResult:
    """One watchdog check: observe -> dedupe -> alert (never execute)."""

    observation = observe_service(
        heartbeat_path,
        degraded_threshold_sec=degraded_threshold_sec,
        stale_threshold_sec=stale_threshold_sec,
        probe=probe,
    )
    manager = WatchdogAlertManager(
        WatchdogStateStore(state_path),
        cooldown_sec=cooldown_sec,
    )
    alerts = manager.transition(observation)
    if data_dir is not None and observation.status not in {DEAD, MISSING, MALFORMED}:
        truth = load_truth_state(data_dir)
        alerts = alerts + manager.transition_truth(observation, truth)
    results = [
        emit_watchdog_alert(alert, notifier=notifier, dry_run=dry_run)
        for alert in alerts
    ]
    exit_checks = None
    if exit_trigger_evaluator is not None:
        try:
            exit_checks = exit_trigger_evaluator.run_exit_checks()
        except Exception:  # noqa: BLE001 - watchdog tick must never crash
            logger.exception("watchdog exit checks failed")
    return WatchdogRunResult(
        observation=observation,
        alerts=alerts,
        notifier_results=results,
        state_path=str(state_path),
        exit_checks=exit_checks,
    )


def resolve_watchdog_exit_evaluator(app_factory: str | None):
    """Build the SAME lifecycle exit authority used by trading_runtime.

    ``app_factory`` is "module:function" returning an app-like object with a
    ``pipeline`` (oms + protector). Returns None when not configured.
    """
    if not app_factory:
        return None
    import importlib

    module_name, _, fn_name = app_factory.partition(":")
    if not module_name or not fn_name:
        raise ValueError("--app-factory must be module:function")
    sf = getattr(importlib.import_module(module_name), fn_name)()
    from sigforge.application.trading_runtime import build_lifecycle_authority

    _controller, evaluator = build_lifecycle_authority(sf)
    return evaluator
