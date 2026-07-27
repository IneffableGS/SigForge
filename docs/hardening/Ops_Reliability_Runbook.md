# SigForge Operational Reliability Runbook (Phase 4)

| Field | Value |
|---|---|
| **Plane** | Operational Reliability (Phase 4) |
| **Scope** | Execution-plane liveness, alerting, incidents, restart/kill drills |
| **Authority** | Ops requests Safety via `auto:ops`; SafetyStateMachine is the only HALT truth |

---

## 1. Ops health signals

`OpsReliabilityService.evaluate(...)` scores execution-plane liveness into
`healthy | degraded | critical`:

| Check | Critical when | Severity |
|---|---|---|
| `truth` | `truth_verified` is not True | SEV1 |
| `heartbeat` | age ≥ `heartbeat_critical_sec` (default 120s) | SEV1 |
| `heartbeat` | age ≥ `heartbeat_warn_sec` (default 45s) | SEV2 (degraded) |
| `api_failures` | count ≥ `api_failure_critical` (default 5) | SEV1 |
| `safety` | state ≠ normal | informational; sets `block_open` |

`block_open` is TRUE on any critical check OR safety state in {halted, emergency, reducing}.

## 2. Alerting

- Every failed check ALWAYS writes an audit alert (`audit.log_alert`).
- Delivery to the `Notifier` (file sink `data/ops/alerts.jsonl` by default) is gated by `observability.ops.ops_alerts_v0` (default OFF).
- SEV1/SEV2 alerts auto-open an incident when an `IncidentLog` is wired.

## 3. Incident lifecycle

| State | Meaning | Transition |
|---|---|---|
| OPEN | auto-created on SEV1/SEV2 alert | `open_incident(...)` |
| CLOSED | operator ack OR health recovered (recorded) | `close_incident(id, reason=...)` |

**Close conditions (manual):** close an incident only after (a) the underlying
check has returned healthy for at least one `evaluate()` round, AND (b) an
operator has recorded a `close_reason`. Auto-close is a deferred enhancement.

## 4. Escalation contract

- `observability.ops.ops_stops_v0` OFF (default): observe + alert only, NO HALT.
- ON: any critical check → `ops_escalate(reason, kill_switch, ...)` →
  `KillSwitch.trigger(source="auto:ops")` (idempotent; skips confirm). Ops never
  clears Kill and never mutates Execution Truth.
- `observability.ops.ops_block_open_v0` OFF (default): `block_open` is advisory,
  surfaced via `/health`. Opens remain gated by Safety (Phase 2B) + Risk (Phase 3).

---

## 5. Restart drill (runbook template)

| Step | Action | Expected |
|---|---|---|
| 1 | Record pre-restart `/health` (truth_verified, safety_state, ops_score) | snapshot captured |
| 2 | Stop the service process | clean shutdown |
| 3 | Restart service | boots; Execution Truth re-verifies (Phase 1) |
| 4 | `GET /health` | `truth_verified=true`, `safety_state` rehydrated (e.g. still `halted` if it was) |
| 5 | `latest_health()` / `ops_health` blob | last ops report rehydrates (durable) |
| 6 | Confirm open incidents persisted | `IncidentLog.list_open()` unchanged across restart |
| 7 | Log operator + timestamp + outcome | drill record complete |

## 6. Kill drill (runbook template)

| Step | Action | Expected |
|---|---|---|
| 1 | Record pre-drill `/health` + Safety state | snapshot captured |
| 2 | Trigger an ops-critical condition (e.g. stall heartbeat) with `ops_stops_v0=ON` in a drill env | `evaluate()` emits SEV1 alert + opens incident |
| 3 | Confirm Safety HALT | `SafetyStateMachine.state == halted`, source `auto:ops` in audit |
| 4 | Confirm opens blocked | Safety/Risk deny OPEN/ADD/REVERSE; CLOSE allowed |
| 5 | Recover the condition | check returns healthy next round |
| 6 | Manual clear Kill (operator confirm) + close incident with reason | Safety NORMAL; incident CLOSED |
| 7 | Log operator + timestamps + evidence (audit lines) | drill record complete |

---

## 7. Drill record template

```text
Date/Time (UTC):
Operator:
Drill type: [ ] Restart  [ ] Kill
Env: [ ] paper  [ ] testnet  [ ] live
Pre-state (/health): truth_verified=  safety_state=  ops_score=  block_open=
Actions taken:
Observed alerts (audit alert_type / severity):
Incidents opened (id / severity / reason):
Safety transitions (old -> new / source):
Recovery + close (incident id / close_reason):
Post-state (/health):
Outcome: [ ] PASS  [ ] FAIL
Notes:
```
