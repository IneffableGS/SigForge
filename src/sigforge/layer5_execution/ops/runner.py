from __future__ import annotations
from datetime import datetime, timezone

_HEARTBEAT_TS_KEYS = ("timestamp", "ts", "updated_at", "heartbeat_at")


class OpsReliabilityRunner:
    """纯库式驱动：采集执行面输入 → OpsReliabilityService.evaluate()。无线程/定时器。"""

    def __init__(self, service, *, repository, data_dir="data", circuit_breaker=None, exchange=None):
        self.service = service
        self.repo = repository
        self.data_dir = data_dir
        self.circuit_breaker = circuit_breaker
        self.exchange = exchange

    def _truth_verified(self):
        blob = self.repo.load_execution_truth_state()
        if blob is None:
            return None
        return bool(blob.get("truth_verified"))

    def _safety_state(self):
        try:
            from sigforge.layer5_execution.safety.machine import SafetyStateMachine

            return str(SafetyStateMachine(self.repo).state.value)
        except Exception:  # noqa: BLE001
            return "unknown"

    def _heartbeat_age_sec(self):
        try:
            from sigforge.application.freqtrade_worker import read_freqtrade_heartbeat

            hb = read_freqtrade_heartbeat(self.data_dir)
        except Exception:  # noqa: BLE001
            return None
        if not hb:
            return None
        raw = None
        for k in _HEARTBEAT_TS_KEYS:
            if hb.get(k):
                raw = hb.get(k)
                break
        if raw is None:
            return None
        try:
            ts = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            return (datetime.now(timezone.utc) - ts).total_seconds()
        except (ValueError, TypeError):
            return None

    def _api_failures(self):
        return int(getattr(self.circuit_breaker, "api_failure_count", 0) or 0)

    def tick(self, *, trace_id=None) -> dict:
        if self.repo is None:
            return {"skipped": True, "reason": "no_repository"}
        report = self.service.evaluate(
            truth_verified=self._truth_verified(),
            safety_state=self._safety_state(),
            heartbeat_age_sec=self._heartbeat_age_sec(),
            api_failure_count=self._api_failures(),
            trace_id=trace_id,
        )
        return report.to_report()
