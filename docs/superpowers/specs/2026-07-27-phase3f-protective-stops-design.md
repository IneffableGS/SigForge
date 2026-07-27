# Phase 3F — Protective Stops (P0-3) Design

| Field | Value |
|---|---|
| **Document ID** | SIGFORGE-P3F-DESIGN-2026-07 |
| **Phase** | 3F — Protective Stops / Protective Exits (P0-3) |
| **Status** | DESIGN — approved sections; pending user spec review |
| **Date** | 2026-07-27 |
| **Branch** | `develop/production-hardening` |
| **Canonical design** | RCAS §4.4 (Stops scope note), §5 (Risk↔Safety), §7/§8 |
| **Depends on** | Execution Truth **DONE** (P0-2) · Safety Control Plane **DONE** (Kill/Flatten, P0-4) · Risk Control Plane **DONE** (P0-1, 3C–3E) |
| **Scope decision** | **Harden the existing `Protector`** (not a rewrite) |

---

## 1. Problem & Gap

`src/sigforge/layer5_execution/protector.py` already exists and is wired into
the pipeline (`Pipeline.run_protector()`), with SL/TP replenishment, trailing
stops, near-liquidation force-reduce, freqtrade-bridge monitoring, and an audit
hook (`AuditLogger.log_protector`). It also has tests
(`tests/test_protector.py`, `tests/test_protector_bridge.py`).

P0-3 is therefore a **hardening delta**, not greenfield work. The gaps against
the RCAS §4.4 design reserve ("Stops consume Truth sizes; failures escalate to
Safety, not invent exits") and the roadmap acceptance ("保护性退出演练通过";
"所有触发写审计") are:

1. **Failures do not escalate to Safety.** Replenish/cancel/force-reduce
   failures are only appended to `report["errors"]`; no Kill/Flatten linkage.
2. **No Truth gate.** Protector acts on local positions without checking
   Execution Truth trust; a degraded/untrusted truth state can drive stop
   actions on wrong sizes.
3. **No formal P0-3 evidence.** No Phase 3F report, no drill checklist, P0-3
   tracker still OPEN.

## 2. Scope

### In scope (3F-1 … 3F-4)
Failure → Safety escalation (graded), Truth-trust gate (fail-closed skip),
per-position consecutive-miss counter with durable persistence, audit fields,
feature-flag gating, integration tests, verification report + drill checklist,
P0-3 tracker closure.

### Out of scope (deferred, explicit Known Gaps)
- Bridge/freqtrade-backend Safety escalation (this wave is **native backend
  only**; existing bridge force-reduce path is unchanged).
- Periodic scheduler/driver for `run_once()` (Phase 4 Operational Reliability).
- Changing the `Position` contract.
- Re-implementing Truth reconciliation (owned by P0-2 Execution Truth Plane).

## 3. Hard Rules (non-bypass boundary)

1. Protector only **requests** Safety. It never writes
   `TradingContext.kill_switch`, never clears Kill, never invents an exit path
   outside the escalation module.
2. Escalation to Kill/Flatten happens in **exactly one place**:
   `protector_escalation.py` (mirrors Phase 3E `risk/actions.py`).
3. Escalation is evaluated only when Execution Truth is trusted; otherwise the
   round is skipped fail-closed.
4. All escalations and skips are written to audit.
5. Feature-flag `protector_stops_v0` defaults **off** → legacy behaviour and
   existing tests unchanged.

## 4. Components

### 4.1 `layer5_execution/protector_escalation.py` (new) — single Safety boundary
Pure mapping, duck-typed Safety deps (no pydantic), Safety-layer idempotent.

```text
escalate_protector_failures(failures, *, kill_switch, emergency_flatten=None)
    -> ProtectorEscalationResult

failure kind = "orphan_protection"        -> KillSwitch.trigger(source="auto:protector")            # HALT
failure kind = "liquidation_unrecoverable"-> Kill + EmergencyFlatten.request(source="auto:protector_unrecoverable")  # EMERGENCY
empty list                                -> no Safety call
```

`ProtectorEscalationResult` carries a per-item list `{position_id, kind,
source, safety_action, ok}` for audit. This is the ONLY module that calls
`kill_switch.trigger` / `emergency_flatten.request` in the stops path.

### 4.2 `layer5_execution/protector.py` (modified) — hardened Protector
Constructor gains optional injections (all default to legacy-off):
`kill_switch=None`, `emergency_flatten=None`, `protector_stops_v0: bool=False`,
`escalate_after_misses: int=3`.

New internal helpers:
- Miss-counter persistence over a dedicated `protector_state` blob
  (`repo.set_state/get_state`, same pattern as Phase 3E `risk_state`):
  `{position_id: {miss_count, last_kind, last_reason, last_ts}}`.
- Truth gate at the start of `run_once()`.
- Escalation collection at the end of `run_once()`.

### 4.3 `Position` contract — unchanged.

### 4.4 Safety interface — reused
`KillSwitch(repository).trigger(...)`, `EmergencyFlatten(repository,
exchange).request(...)` — same as Phase 3E.

## 5. Truth Gate & Escalation Rules

### 5.1 Truth gate (fail-closed)
At `run_once()` start read `repo.load_execution_truth_state()`:
- Missing or `truth_verified != True` (degraded) → do **not** place orders,
  do **not** escalate; set `report["skipped_untrusted"]=True` and return.
  Rationale: acting on unverified position sizes can cause harm; consistent
  with Risk Plane fail-closed.
- Trusted → run protection + counting + escalation.

Position set still comes from `repo.list_open_positions()`; the Truth Plane
(P0-2) owns reconciliation, so Protector consumes its corrected result rather
than re-reconciling.

### 5.2 Per-position miss counter (state machine)
Each open position, per round:
- Protection in place / replenished successfully → `miss_count = 0`.
- Orphan protection action fails (replenish SL/TP or trailing re-arm throws or
  returns no order id) → `miss_count += 1`, `last_kind="orphan_protection"`.
- Position closed / gone → remove its entry from the blob.

### 5.3 Escalation triggers (evaluated at end of round)
1. **Orphan protection:** `miss_count >= escalate_after_misses` (default 3)
   → escalate `kind="orphan_protection"` → HALT. Counter is **not** reset on
   escalation (miss persists; Kill is idempotent, avoiding per-round
   amplification).
2. **Unrecoverable liquidation:** near-liquidation danger AND the force-reduce
   market order fails (native `create_entry_order` throws) → escalate
   **immediately** (no N-round wait) `kind="liquidation_unrecoverable"` →
   EMERGENCY.
3. **Transient recoverable error** (single failure below threshold) → audit
   only; retried next round.

### 5.4 Idempotency
Safety layer guarantees idempotent Kill/Flatten (verified in Phase 2B/3E).
Protector re-requests each round while the miss persists; Safety absorbs
duplicates, keeping the account HALTED as long as protection is missing.

### 5.5 Bridge backend
`_uses_bridge_monitoring()` (freqtrade) path is unchanged this wave. Escalation
applies to `execution_backend="native"` only. Bridge Safety escalation is a
documented Known Gap.

## 6. Config

`config/sigforge_risk.yaml` + `config/soak_testnet/sigforge_risk.yaml`:
- Add `protector_escalate_after_misses: 3`.
- Reuse existing `liquidation_buffer_pct: 0.2` for near-liquidation distance
  (passed into `Protector.liquidation_warn_pct` by the pipeline; no duplicate
  key).
- No other new keys (YAGNI). Injected via constructor; no new config parser.

## 7. Wiring & Audit

### 7.1 Feature-flag gating (zero-regression default)
- `Pipeline.__init__` gains `protector_stops_v0: bool=False`, and injects the
  already-constructed `kill_switch` / `emergency_flatten` (available from Phase
  2B) into `Protector`.
- Flag off → `escalate` never called, `protector_state` never touched, no
  Safety side effect; existing protector tests stay green.

### 7.2 Audit fields (extend existing report → `AuditLogger.log_protector`)
Existing report keys retained; add:
- `report["escalations"]`: `list[{position_id, kind, source, safety_action, ok}]`
- `report["skipped_untrusted"]`: `bool`
- `report["miss_counts"]`: `{position_id: int}` (end-of-round snapshot)
- Fix: `Pipeline.run_protector()` calls `self.audit.log_protector(report,
  trace_id=...)` (currently `propose()` runs the protector but does not audit
  it) so "所有触发写审计" holds.

## 8. Sub-phases (TDD; each RED → GREEN + check)

- **3F-1 Escalation mapping (pure):** `protector_escalation.py`. Pure unit tests
  (duck-typed Safety stubs), no pydantic.
- **3F-2 Protector counter + Truth gate + escalation wiring:** counter helper
  (`protector_state` blob), Truth gate, end-of-round escalation, flag.
- **3F-3 Pipeline flag wiring + audit:** inject Safety + flag; `run_protector`
  audit call.
- **3F-4 Integration + report + P0-3 close:** integration tests, Phase 3F
  report, drill checklist, Change Log, tracker P0-3 → DONE, RCAS §4.4/§7 status,
  roadmap "保护性退出演练通过" tick.

## 9. Test Matrix

| Sub-phase | Cases |
|---|---|
| 3F-1 | orphan → HALT only (Kill once, no Flatten); liquidation_unrecoverable → Kill+Flatten; empty → no call; mixed list → each mapped; `source` prefixes correct |
| 3F-2 | misses < N no escalation; == N escalate HALT; success resets counter; counter persists across new Protector on same repo; closed position entry removed; liquidation force-reduce failure escalates EMERGENCY immediately; Truth degraded → `skipped_untrusted` + no orders/no escalation; flag off → zero side effects (regression) |
| 3F-3 | flag on → pipeline injects Safety + `log_protector` called with new fields; flag off → unchanged |
| 3F-4 | e2e: orphan 3 rounds → Safety HALTED (Phase 2B SM assert); unrecoverable liquidation → EMERGENCY; all escalations audited; non-bypass (no direct kill_switch write) |

Verification: local `.venv` is broken (base 3.11 removed) and network blocked,
so pure module (3F-1) is verified by Py3.12 direct-module-load lab checks;
pydantic-dependent suites (3F-2/3/4) are written as pytest and marked
env-pending for a real run once the environment is restored.

## 10. P0-3 Acceptance / Closure

- [ ] Missing protection → replenish; replenish/cancel failure → graded Safety
  escalation (HALT / EMERGENCY); no invented exit, no bypass.
- [ ] Truth untrusted → fail-closed skip (no wrong-size action).
- [ ] All triggers audited.
- [ ] Protective-exit drill checklist archived (roadmap "保护性退出演练通过").
- [ ] `P0_Issue_Tracker.md` P0-3 → DONE with evidence file link.

## 11. Known Gaps (deferred)

1. Bridge/freqtrade backend Safety escalation (native-only this wave).
2. Periodic `run_once()` scheduler/driver → Phase 4.
3. Real pytest execution pending environment restore.

```text
Phase 3F Protective Stops = DESIGN (pending user spec review)
Next: writing-plans → implementation 3F-1 … 3F-4
```
