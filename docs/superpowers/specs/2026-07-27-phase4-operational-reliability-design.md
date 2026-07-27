# Phase 4 — Operational Reliability Plane: Design Spec

| Field | Value |
|---|---|
| **Date** | 2026-07-27 |
| **Phase** | 4 — Operational Reliability Plane |
| **Branch** | `develop/production-hardening` |
| **Design authority** | `docs/hardening/Production_Hardening_Roadmap_v2.md` §"Phase 4"; RCAS / SCAS (Safety) |
| **Status** | PROPOSED (self-reviewed) |
| **Predecessors** | Phase 1 Truth · Phase 2 Safety · Phase 3 Risk (all COMPLETE) |

---

## 1. Objective

故障可发现、可响应、可复盘 — make execution-plane failures **observable, actionable, and reviewable** without inventing a new halt authority. Phase 4 adds an **Operational Reliability layer on top of** the existing Truth/Safety/Risk planes; it never bypasses them.

## 2. Roadmap acceptance criteria (must all pass)

1. 关键失败（Sync / Kill / 下单 / 行情心跳）必告警.
2. Health 恶化可触发 block-open 或升级告警（合同明确）.
3. Incident：级别、记录、关闭条件.
4. Restart / Kill Drill 有运维记录模板.

## 3. Existing building blocks (reuse, do NOT duplicate)

| Block | Location | Role in Phase 4 |
|---|---|---|
| `Metrics` (Prometheus) | `core/observability/metrics.py` | emit ops gauges/counters at `GET /metrics` |
| `GET /health` | `api/app.py` | upgrade from static `{status:ok}` to real OpsHealth summary |
| `CircuitBreaker` | `layer5_execution/risk/circuit_breaker.py` | keep as venue-API failure counter; route its halt through Safety |
| `SafetyStateMachine` | `layer5_execution/safety/machine.py` | single HALT authority (read `.state`, `.opens_allowed()`) |
| `KillSwitch` / `EmergencyFlatten` | `safety/kill.py`, `safety/flatten.py` | escalation targets (`auto:` sources skip confirm) |
| `audit.log_alert(alert_type, payload, trace_id)` | `audit/logger.py` | audit sink for every alert (always on) |
| `Repository.get_state/set_state` | `persistence/repository.py` | durable ops-health + incident blobs |
| Execution Truth blob | `repo.load_execution_truth_state()` | health input: `truth_verified` |
| `ObservabilitySettings` | `core/config/settings.py` | host new `ops` config subsection |

**Out of scope / stays separate:** `application/layer_health.py` (data-pipeline layers 1–3) and `application/alerts/*` (signal-opportunity alerts). Phase 4 is execution-plane only.

## 4. Design decisions (approved)

### D1 — Single HALT truth (CircuitBreaker → Safety)
`CircuitBreaker` remains a local venue-API failure counter, but crossing its threshold no longer sets an independent `trading_halted` flag as the source of truth. Instead a new **ops escalation boundary** requests `KillSwitch.trigger(source="auto:ops")`. The `CircuitBreaker.trading_halted` field is retained for backward compat but is advisory; the authoritative halt is Safety state. Mirrors Phase 3E/3F: one boundary module is the ONLY ops caller of Kill/Flatten.

### D2 — Notifier interface with file sink default
New `Notifier` protocol: `notify(alert) -> bool`. Ships with `FileNotifier` (append JSONL to `data/ops/alerts.jsonl`) and `NullNotifier` (default). Delivery is **flag-gated** (`ops_alerts_v0`, default OFF). Real transports (Lark/webhook) are a documented future extension — not built now (network blocked). Every alert ALSO goes to `audit.log_alert` regardless of flag, so audit is never lost.

### D3 — Execution-plane OpsHealth
New `OpsHealth` computes a structured health snapshot from execution-plane signals only:
- `truth_verified` (from Truth blob)
- `safety_state` (from SafetyStateMachine)
- `heartbeat_age_sec` (native/bridge heartbeat file mtime vs now; None if N/A)
- `api_failure_count` (from CircuitBreaker)
- `last_order_age_sec` (optional; None if unavailable — do NOT invent a store)

Produces `OpsHealthReport(ok: bool, score: str in {healthy,degraded,critical}, checks: list, block_open: bool)`. `block_open` is TRUE when any **critical** check trips (config thresholds). Health is **advisory to opens**: it can request block-open, but never clears Safety and never mutates Truth.

### D4 — Incident record (durable, append-only)
New `IncidentLog` writes incidents to an independent `ops_incidents` blob via `repo.get_state/set_state` (JSON list, capped). Schema: `{incident_id, opened_at, severity in {SEV1,SEV2,SEV3}, source, reason, status in {OPEN,CLOSED}, closed_at, close_reason}`. `open_incident(...)` and `close_incident(id, reason)`. Alerts of SEV1/SEV2 auto-open an incident; closing is manual/explicit (close condition = operator ack or health recovers, recorded).

### D5 — Health→action contract (explicit)
`OpsReliabilityService.evaluate()`:
1. build `OpsHealthReport`
2. for each failed **critical** check → emit alert (audit + notifier) + open incident + (if `ops_stops_v0` AND critical class == halt-worthy) request Safety HALT via ops boundary
3. for **degraded** checks → alert (SEV2/SEV3) + set `block_open` advisory, NO HALT
4. persist `ops_health` blob (last report) for `/health` surfacing and restart rehydration
5. return report

Guard/opens coupling: opens are ALREADY gated by Safety (Phase 2B) + Risk (Phase 3). Phase 4 adds an **advisory** block-open signal surfaced via `/health` and the persisted `ops_health.block_open`; wiring it as a hard pre-open gate is behind `ops_block_open_v0` (default OFF) to preserve zero regression. When OFF, Phase 4 is observe+alert only.

### D6 — Feature flags (all default OFF = zero regression)
- `ops_alerts_v0` — enable notifier delivery (audit always on).
- `ops_stops_v0` — enable ops→Safety HALT escalation (CircuitBreaker + critical health).
- `ops_block_open_v0` — enable advisory block-open as a hard pre-open gate.

## 5. Module layout

```
src/sigforge/layer5_execution/ops/
  __init__.py
  health.py          # OpsHealth, OpsHealthReport, OpsCheck
  notifier.py        # Notifier protocol, NullNotifier, FileNotifier, Alert
  incident.py        # IncidentLog (durable ops_incidents blob)
  escalation.py      # ops_escalate(...) — ONLY ops caller of Kill/Flatten
  service.py         # OpsReliabilityService.evaluate() — orchestration (D5)
```
Config: `ObservabilitySettings.ops: OpsSettings` (thresholds + flags).
Docs: ops runbook template under `docs/hardening/`.

## 6. Non-goals / Known gaps (deferred)

1. External alert transport (Lark/webhook/email) — interface only; file sink now.
2. Full metrics dashboard/Grafana — emit Prometheus gauges; dashboards are ops-side.
3. Automatic incident close — health-recovery auto-close deferred; manual close now.
4. Scheduler/cron driver for periodic `evaluate()` — Phase 4 delivers the callable; the loop is a thin runner (may be a small Phase 4 task or deferred).
5. `last_order_age` requires an order-timestamp store not guaranteed present — None-safe until a source exists.

## 7. Verification strategy (env constraint)

`.venv` broken + network blocked → real `pytest` env-pending. Verify pure modules (health scoring, notifier, incident state machine, escalation dispatch) via Py3.12 `importlib` direct-load + logic harness (`.scratch`); pydantic/service paths via `ast.parse` + duck-typed harness. Mirror the Phase 3F verification method exactly.

## 8. Acceptance mapping

| Roadmap criterion | Delivered by | Flag |
|---|---|---|
| 关键失败必告警 (sync/kill/order/heartbeat) | `OpsReliabilityService` + `Notifier` + `audit.log_alert` | audit always; delivery `ops_alerts_v0` |
| Health 恶化 → block-open/升级 | `OpsHealth` `block_open` + escalation contract (D5) | `ops_block_open_v0` / `ops_stops_v0` |
| Incident 级别/记录/关闭 | `IncidentLog` (SEV1–3, OPEN/CLOSED) | always (durable) |
| Restart/Kill Drill 运维模板 | `docs/hardening/Ops_Reliability_Runbook.md` | docs |

```text
Phase 4 = OBSERVE + ALERT + ESCALATE on top of Truth/Safety/Risk
All new behavior flag-gated OFF by default = zero regression
Single HALT authority = SafetyStateMachine (ops requests, never bypasses)
```
