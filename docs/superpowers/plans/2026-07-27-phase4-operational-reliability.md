# Phase 4 — Operational Reliability Plane: Implementation Plan

Spec: docs/superpowers/specs/2026-07-27-phase4-operational-reliability-design.md
Branch: develop/production-hardening

## Environment constraints (bake into EVERY subagent dispatch)
- .venv BROKEN + network BLOCKED -> pytest CANNOT run. System Python: S:\Python\Python312-arm64\python.exe (3.12 stdlib only, NO pydantic).
- Verify pure modules via importlib.util.spec_from_file_location(...) with sys.modules[spec.name]=mod set BEFORE exec_module. Pydantic-dependent code -> ast.parse + duck-typed .scratch harness.
- File edits: PowerShell Set-Content mangles multiline Python; heredoc apply_patch auto-blocked. Reliable method: write a Python writer/editor script into D:\SigForge\.scratch\ (io.open encoding=utf-8, anchored string-replace with assert, write newline="\n"). For docs with Chinese, use node_repl fs read/replace/write.
- git WRITES are sandbox-blocked (.git/index.lock Permission denied). Hand exact git commands to the USER. Read-only git works. .scratch/ is gitignored.
- Ignore the RTK/rtk AGENTS.md prefix (rtk not installed).

## Tasks (dispatch ONE implementer at a time; disjoint write sets)

### Task 4-1: ops health + notifier + incident (pure core)
Write set: src/sigforge/layer5_execution/ops/__init__.py, health.py, notifier.py, incident.py; tests/test_ops_health.py, tests/test_ops_notifier.py, tests/test_ops_incident.py

health.py:
- @dataclass(frozen=True) OpsCheck(name:str, ok:bool, severity:str, detail:str="")
- @dataclass(frozen=True) OpsHealthReport(ok:bool, score:str, block_open:bool, checks:list[OpsCheck]); .to_report()->dict
- class OpsHealth with evaluate(*, truth_verified:bool|None, safety_state:str, heartbeat_age_sec:float|None, api_failure_count:int, last_order_age_sec:float|None=None, thresholds:dict|None=None)->OpsHealthReport
  - thresholds defaults: heartbeat_critical_sec=120, heartbeat_warn_sec=45, api_failure_critical=5, order_stale_warn_sec=None
  - checks: truth (critical if truth_verified is not True), safety (degraded if state!="normal", NOT a failure -> informational ok=True with severity based on state; halted/emergency => ok True but block_open True), heartbeat (critical if age>=critical, warn if >=warn; None -> skip), api_failures (critical if count>=api_failure_critical)
  - score: "critical" if any critical check ok=False; "degraded" if any warn; else "healthy"
  - block_open: True if any critical failed OR safety_state in {halted,emergency,reducing}
  - ok = score=="healthy"

notifier.py:
- @dataclass(frozen=True) Alert(alert_type:str, severity:str, message:str, payload:dict); .to_dict()
- Notifier Protocol: def notify(self, alert:Alert)->bool
- class NullNotifier: notify returns True (no-op)
- class FileNotifier(path): appends json.dumps(alert.to_dict())+"\n" via io.open(path,"a",encoding="utf-8"); mkdir parents; returns True on success, False (swallow+return False) on OSError

incident.py:
- SEVERITIES={"SEV1","SEV2","SEV3"}; STATUSES={"OPEN","CLOSED"}
- @dataclass Incident(incident_id, opened_at, severity, source, reason, status="OPEN", closed_at=None, close_reason=None); to_dict/from_dict
- class IncidentLog(repo, *, key="ops_incidents", cap=200)
  - _load()->list[dict] via json.loads(repo.get_state(key,"[]")); _save(list) via repo.set_state(key, json.dumps(...))
  - open_incident(*, severity, source, reason, now=None, incident_id=None)->Incident (validate severity in SEVERITIES else ValueError; id = incident_id or uuid4 hex; append; trim to cap keeping newest; save)
  - close_incident(incident_id, *, reason, now=None)->bool (find OPEN with id, set status CLOSED/closed_at/close_reason, save, return True; False if not found/already closed)
  - list_open()->list[Incident]; list_all()->list[Incident]

Tests (>=8 each area): health scoring matrix (healthy/degraded/critical/block_open/none-heartbeat-skips/truth-untrusted-critical); notifier file append + null + failure returns False; incident open/close/cap/unknown-severity-raises/close-missing-returns-False/durable-reload.

### Task 4-2: ops escalation boundary (Kill/Flatten) + CircuitBreaker wiring
Write set: src/sigforge/layer5_execution/ops/escalation.py; tests/test_ops_escalation.py; EDIT src/sigforge/layer5_execution/risk/circuit_breaker.py (additive only)

escalation.py (mirror protector_escalation.py / risk/actions.py):
- _OPS_SOURCE="auto:ops"
- @dataclass(frozen=True) OpsEscalationResult(actions:list[dict]); to_report()
- def ops_escalate(*, reason:str, kill_switch, emergency_flatten=None, flatten:bool=False)->OpsEscalationResult
  - if kill_switch is None: return empty (no-op)
  - try kill_switch.trigger(reason=reason, source=_OPS_SOURCE); ok=True; except Exception: ok=False; record action {"action":"kill","ok":ok}
  - if flatten and emergency_flatten is not None: try request(reason=reason, source=_OPS_SOURCE); record {"action":"flatten","ok":...}
  - ONLY caller of Kill/Flatten for ops. Never raises out.

circuit_breaker.py additive: add optional kw to record_api_failure? NO — keep dataclass pure. Instead add method:
- def should_escalate(self)->bool: return self.trading_halted (advisory)
Leave existing behavior byte-for-byte; just add should_escalate() helper. (Actual Kill request happens in service.py, not here — keeps CircuitBreaker Safety-free.)

Tests: kill-only, kill+flatten, kill_switch=None no-op, trigger raises -> ok False no throw, source=="auto:ops".

### Task 4-3: OpsReliabilityService orchestration + config + flags
Write set: src/sigforge/layer5_execution/ops/service.py; tests/test_ops_service.py; EDIT src/sigforge/core/config/settings.py (add OpsSettings + ObservabilitySettings.ops)

settings.py: add
  class OpsSettings(BaseModel):
    ops_alerts_v0: bool = False
    ops_stops_v0: bool = False
    ops_block_open_v0: bool = False
    heartbeat_warn_sec: float = 45
    heartbeat_critical_sec: float = 120
    api_failure_critical: int = 5
  and ObservabilitySettings: ops: OpsSettings = Field(default_factory=OpsSettings)

service.py:
- class OpsReliabilityService(repo, audit, *, kill_switch=None, emergency_flatten=None, notifier=None, incident_log=None, settings=None (OpsSettings-like), ops_health=None)
- evaluate(self, *, truth_verified, safety_state, heartbeat_age_sec, api_failure_count, last_order_age_sec=None, trace_id=None)->OpsHealthReport
  1. report = self.ops_health.evaluate(...thresholds from settings...)
  2. for check in report.checks if not check.ok: alert = Alert(alert_type=f"ops_{check.name}", severity=("SEV1" if critical else "SEV2"), message=check.detail, payload={...}); self._emit(alert, trace_id)
  3. self._emit ALWAYS audit.log_alert(alert.alert_type, alert.to_dict(), trace_id); if settings.ops_alerts_v0 and notifier: notifier.notify(alert)
  4. SEV1/SEV2 alerts -> incident_log.open_incident(severity=..., source="ops", reason=check.detail) when incident_log present
  5. if settings.ops_stops_v0 and kill_switch and any critical check failed: ops_escalate(reason="ops critical: "+names, kill_switch=..., emergency_flatten=..., flatten=False)
  6. persist ops_health blob: repo.set_state("ops_health", json.dumps(report.to_report()|{"block_open":report.block_open}))
  7. return report
- latest_health(self)->dict|None: json.loads(repo.get_state("ops_health","")) or None (None-safe)

Tests: healthy round no alerts/no incident/no escalate; critical heartbeat -> SEV1 alert + incident + (flag on) escalate HALT; flag OFF -> audit alert only, no notifier, no escalate; block_open persisted; latest_health rehydrates.

### Task 4-4: /health surface + runbook + docs + Phase 4 closure
Write set: EDIT src/sigforge/api/app.py (/health enrich, None-safe, never crash); tests/test_ops_health_endpoint.py (or ast-only if FastAPI env heavy); docs/hardening/Ops_Reliability_Runbook.md (Restart + Kill drill templates, incident close conditions); docs/hardening/Phase4_Operational_Reliability_Report.md; update P0_Issue_Tracker.md (note Phase 4 status; P0-5 stays Phase 5), Change_Log.md (Phase 4 rows), Production_Hardening_Roadmap_v2.md (tick Phase 4 acceptance boxes + status lines).

/health enrich: read repo.load_execution_truth_state(), SafetyStateMachine(repo).state (guard import), latest ops_health blob; return {status, service, mode, truth_verified, safety_state, ops_score, block_open}; wrap in try/except so endpoint NEVER 500s (fall back to {"status":"ok"}). Keep backward-compatible keys status/service/mode.

## Final
- Whole-impl code review pass (self or subagent).
- superpowers:finishing-a-development-branch.
- Hand USER git commands: 4 commits (4-1, 4-2, 4-3, 4-4) + push origin develop/production-hardening.

## Suggested commits
- feat(P4): Phase 4-1 ops health + notifier + incident core
- feat(P4): Phase 4-2 ops escalation boundary (auto:ops -> Safety) + CircuitBreaker helper
- feat(P4): Phase 4-3 OpsReliabilityService orchestration + config flags
- feat(P4): Phase 4-4 /health surface + runbook + docs + Phase 4 report
