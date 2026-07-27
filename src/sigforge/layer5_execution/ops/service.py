from __future__ import annotations

import json

from sigforge.layer5_execution.ops.escalation import ops_escalate
from sigforge.layer5_execution.ops.health import OpsHealth
from sigforge.layer5_execution.ops.notifier import Alert, NullNotifier

_HEALTH_KEY = "ops_health"


class OpsReliabilityService:
    """Phase 4 orchestration: health -> alert -> incident -> (flag) Safety HALT.

    Advisory to opens; requests Safety via the single auto:ops boundary, never
    bypasses Truth/Safety/Risk. All escalation/delivery is flag-gated (default OFF);
    audit logging is always on.
    """

    def __init__(
        self,
        repository,
        audit,
        *,
        kill_switch=None,
        emergency_flatten=None,
        notifier=None,
        incident_log=None,
        settings=None,
        ops_health=None,
    ) -> None:
        self.repo = repository
        self.audit = audit
        self.kill_switch = kill_switch
        self.emergency_flatten = emergency_flatten
        self.notifier = notifier or NullNotifier()
        self.incident_log = incident_log
        self.settings = settings
        self.ops_health = ops_health or OpsHealth()

    def _flag(self, name: str) -> bool:
        return bool(getattr(self.settings, name, False))

    def _thresholds(self) -> dict:
        s = self.settings
        if s is None:
            return {}
        return {
            "heartbeat_warn_sec": getattr(s, "heartbeat_warn_sec", 45.0),
            "heartbeat_critical_sec": getattr(s, "heartbeat_critical_sec", 120.0),
            "api_failure_critical": getattr(s, "api_failure_critical", 5),
        }

    def _emit(self, alert: Alert, trace_id) -> None:
        # Audit is always on; notifier delivery is flag-gated.
        self.audit.log_alert(alert.alert_type, alert.to_dict(), trace_id=trace_id)
        if self._flag("ops_alerts_v0"):
            self.notifier.notify(alert)

    def evaluate(
        self,
        *,
        truth_verified,
        safety_state,
        heartbeat_age_sec,
        api_failure_count,
        last_order_age_sec=None,
        trace_id=None,
    ):
        report = self.ops_health.evaluate(
            truth_verified=truth_verified,
            safety_state=safety_state,
            heartbeat_age_sec=heartbeat_age_sec,
            api_failure_count=api_failure_count,
            last_order_age_sec=last_order_age_sec,
            thresholds=self._thresholds(),
        )

        critical_names = []
        for check in report.checks:
            if not check.ok:
                severity = "SEV1" if check.severity == "critical" else "SEV2"
                if check.severity == "critical":
                    critical_names.append(check.name)
                alert = Alert(
                    alert_type="ops_" + check.name,
                    severity=severity,
                    message=check.detail,
                    payload={"score": report.score, "block_open": report.block_open},
                )
                self._emit(alert, trace_id)
                if (
                    self.incident_log is not None
                    and self.incident_log.find_open_by_check(check.name) is None
                ):
                    self.incident_log.open_incident(
                        severity=severity,
                        source="ops",
                        reason=check.detail,
                        check=check.name,
                    )
            else:
                if (
                    self.incident_log is not None
                    and self.incident_log.find_open_by_check(check.name) is not None
                ):
                    self.incident_log.close_by_check(
                        check.name, reason="auto:recovered"
                    )

        escalations = []
        if (
            self._flag("ops_stops_v0")
            and self.kill_switch is not None
            and critical_names
        ):
            result = ops_escalate(
                reason="ops critical: " + ", ".join(critical_names),
                kill_switch=self.kill_switch,
                emergency_flatten=self.emergency_flatten,
                flatten=False,
            )
            escalations = result.to_report()

        self._persist(report, escalations)
        return report

    def _persist(self, report, escalations) -> None:
        blob = report.to_report()
        blob["escalations"] = escalations
        self.repo.set_state(_HEALTH_KEY, json.dumps(blob, ensure_ascii=False))

    def latest_health(self):
        raw = self.repo.get_state(_HEALTH_KEY, "")
        if not raw:
            return None
        try:
            return json.loads(raw)
        except (ValueError, TypeError):
            return None
