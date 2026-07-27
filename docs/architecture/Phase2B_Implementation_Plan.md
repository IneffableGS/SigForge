# Phase 2B Implementation Plan — Safety Control Plane

| Field | Value |
|---|---|
| **Document ID** | SIGFORGE-P2B-PLAN-2026-07 |
| **Phase** | 2B-0 — Implementation Preparation |
| **Status** | **APPROVED** (prep complete; await `Start Phase 2B-1`) |
| **Date** | 2026-07-25 |
| **Canonical design** | [`Safety_Control_Plane_Architecture_Specification.md`](./Safety_Control_Plane_Architecture_Specification.md) (**FROZEN** v1.0) |
| **Freeze review** | [`../hardening/Safety_Control_Plane_Freeze_Review_Report.md`](../hardening/Safety_Control_Plane_Freeze_Review_Report.md) |
| **Branch** | `develop/production-hardening` |
| **Code in 2B-0** | **NONE** |

---

## 0. Scope & Rules

### In scope (2B-1 … 2B-5)

Kill HALT · Live Safety Gate · Emergency Flatten · Safety persistence/audit · Admin CLI · Integration tests.

### Out of scope

- Changing Execution Truth contracts / SEV-1 / skip-forbid  
- Risk Plane (Daily Loss / DD / Stops)  
- Full Ops alerting plane (Phase 4) — only minimum event emit  
- Multi-venue / Institution  

### Hard rules (from SCAS)

```text
Kill = HALT (never silent flatten)
Flatten = Lock → Truth size → Cancel → Reduce-only → Recon → HALTED
No invent fills / no local-cache size / no auto-resume
```

---

## 1. Repository Analysis

### 1.1 Capability map

| Area | Current responsibility | Existing capability | Gap vs SCAS | New module? |
|---|---|---|---|---|
| **OMS** | Intent → venue orders; CLOSE / FORCE_REDUCE; cancel protection SL/TP | Single-symbol exit; `cancel_order` via exchange | No Sync-Universe campaign; qty from **local** Position; no `reduceOnly` flag on Binance create | Extend OMS/exchange lightly; **do not** own campaign |
| **EMS / Pipeline** | RiskGuard → OMS; holds `TradingContext` | Kill + Truth block-open already OR-deny | Context Kill not reloaded from Safety store on boot | Wire Safety hydrate in factory/pipeline |
| **Execution Truth** | Startup, recon, Verified, Sync Universe | `TruthSnapshot`, `load_execution_truth_state`, `build_sync_universe`, venue sizes | No `truth_unrecoverable` predicate (Safety owns) | **No** Truth rewrite |
| **Recovery** | Native recovery CLI + Truth Startup | Fail-closed opens; skip forbidden hard modes | Safety incomplete-campaign restart policy missing | Safety store + hydrate |
| **Admin / CLI** | `native-recovery`, `ops-gate`, `mode-promote` | Confirm-token promote discipline | No kill / resume / flatten / safety-gate cmds | Thin CLI over Safety services |
| **Ops** | health_probe, OpsGate (alpha) | Soft emergency read | Probe hardcodes kill OFF; OpsGate ≠ Live Safety Gate | Keep OpsGate separate; Gate = Safety |
| **Database** | `Repository.app_state`, `event_store` | Truth state JSON pattern; event_store schema | No `safety_state` blob / safety events | `save/load_safety_state` + emit |
| **Config** | `kill_switch_v0`, `emergency_gate_v0`, capital limits | Flag discipline; soak already enables kill | No `kill_armed`, flatten flags, auto-escalation toggle | Settings increments |

### 1.2 Key existing hooks (reuse)

| Symbol | Path | Role in 2B |
|---|---|---|
| `TradingState` | `contracts/trading_state.py` | NORMAL / REDUCING / HALTED |
| `TradingContext.kill_switch` | `contracts/trading_context.py` | Runtime latch |
| `activate_emergency` / `clear_emergency` | `application/emergency_gate.py` | Thin Kill latch (extend or wrap) |
| `RiskGuard._kill_switch_hits` / `_truth_verified_hits` | `layer5_execution/risk/guard.py` | Dual block-open (keep) |
| `ModeRuntime.check_readiness` | `application/mode_runtime.py` | Gate precursor → extend or delegate |
| `OMS._execute_close` / `_cancel_position_protection` | `layer5_execution/oms.py` | Flatten submit backend candidate |
| `Exchange.cancel_order` / `fetch_open_orders` / `fetch_position_size` | `exchange/base.py`, `binance.py` | Flatten primitives |
| `Repository.save_execution_truth_state` | `persistence/repository.py` | Pattern for safety_state |
| `EventStore` | `persistence/event_store.py` | Audit/event emit sink |

### 1.3 Recommended new package

```text
src/sigforge/layer5_execution/safety/
  __init__.py
  state.py          # SafetyState model + transitions
  store.py          # load/save via Repository (or thin wrapper)
  kill.py           # arm / trigger / clear / resume
  gate.py           # LiveSafetyGate checklist
  flatten.py        # EmergencyFlatten campaign (single-flight)
  escalation.py     # truth_unrecoverable predicate
  events.py         # structured emit → EventStore / log
```

**Rationale:** Co-locate with execution (Truth sibling); keep `application/emergency_gate.py` as compatibility wrapper calling `safety.kill` to avoid dual sources of truth.

**Alternative rejected:** stuffing Flatten into `protector.py` or Alpha `ops_gate.py` (wrong plane).

---

## 2. Architecture Mapping

```text
SCAS Design                    Existing code                         2B location
────────────────────────────────────────────────────────────────────────────────
Trading Safety Layer    →   TradingState + RiskGuard matrix    →  safety/state.py
                                                                  + RiskGuard reads hydrated ctx
Kill Switch             →   emergency_gate + ctx.kill_switch   →  safety/kill.py
                                                                  + persist + CLI
Live Safety Gate        →   ModeRuntime.check_readiness subset →  safety/gate.py
                                                                  ModeRuntime delegates Hard checks
Emergency Flatten       →   OMS CLOSE + exchange cancel        →  safety/flatten.py
                                                                  OMS/exchange reduce_only param
truth_unrecoverable     →   Truth state + SEV-1 + venue size   →  safety/escalation.py
Audit / events          →   EventStore                         →  safety/events.py
Persistence             →   app_state JSON                     →  Repository.save_safety_state
```

### 2.1 Safety State Machine

| Item | Design |
|---|---|
| **States** | `trading_state`: NORMAL \| REDUCING \| HALTED; `kill_switch` bool; `kill_armed` bool; `flatten_campaign_id` \| null |
| **Persist key** | `app_state["safety_state"]` (JSON) — mirror Truth |
| **Hydrate** | App boot / ModeRuntime bind: load → apply to `TradingContext`; incomplete REDUCING → force HALTED + kill_switch=true |
| **Transitions** | `trigger_kill` → HALTED; `start_flatten` → REDUCING (+ lock); `end_flatten` → HALTED (default); `resume` → NORMAL only if Gate PASS + Truth Verified + confirm |
| **Open path** | RiskGuard OR-deny: Truth opens_blocked **∨** kill_switch **∨** state∈{HALTED,REDUCING} |

### 2.2 Trading Safety Gate — bypass resistance

| Question | Answer |
|---|---|
| **Best hook** | `ModeRuntime.promote` / `check_readiness` **must** call `LiveSafetyGate` for testnet/live; factory live-preflight may soft-check but **cannot** be sole gate |
| **Bypass vectors** | Direct OMS calls; supervisor intents; skipping promote | Mitigations: RiskGuard remains last line for opens; Gate blocks promotion; Kill persist blocks after restart |
| **Hard vs Soft** | paper Soft; testnet/live Hard (fail-closed) |

### 2.3 Kill Switch — entry points

| Entry | Mechanism |
|---|---|
| **Ops CLI** | `admin kill --confirm=KILL_HALT` / `admin resume --confirm=RESUME_TRADING` |
| **Library** | `safety.kill.trigger(ctx, reason, source)` wrapping/superseding `activate_emergency` |
| **Auto** | Escalation may call Kill+Flatten; **not** Kill alone as flatten |
| **Persist** | On every trigger/clear/resume write `safety_state` + emit event |

### 2.4 Emergency Flatten — service vs OMS

| Decision | Detail |
|---|---|
| **Flatten Service** | **Required** — owns lock, universe iterate, cancel-all-open, Truth size resolve, campaign audit |
| **OMS** | Submits per-symbol reduce-only close; **must accept Truth qty** (not local Position.size alone) |
| **Exchange** | Add `reduce_only=True` on create for hard modes (Binance param) |
| **Truth guarantee** | Size from `fetch_position_size` / recon venue map for Sync Universe symbols only; unknown → abort campaign fail-closed |

---

## 3. Data Model Design

### 3.1 `safety_state` (`app_state` JSON blob)

| Field | Type | Purpose | Lifecycle |
|---|---|---|---|
| `schema_version` | str | Migration | Write on save |
| `kill_switch` | bool | Active HALT latch | Set on trigger; clear only on resume |
| `kill_armed` | bool | Gate capability | Config/ops arm; hard modes require true |
| `trading_state` | str | NORMAL/REDUCING/HALTED | Transitioned by Kill/Flatten/Resume |
| `flatten_active` | bool | Single-flight | True during campaign |
| `flatten_campaign_id` | str\|null | Idempotency / audit | New UUID per request |
| `promotion_locked` | bool | Align emergency_gate | Set on Kill; cleared by explicit ops path |
| `last_kill_event` | object\|null | `{ts,source,reason,actor}` | Overwrite on kill |
| `last_flatten_event` | object\|null | `{ts,source,reason,results[]}` | Overwrite on campaign end |
| `gate_last_result` | object\|null | Last Gate checks | Overwrite on gate run |
| `updated_at` | ISO8601 | Freshness | Every save |

**Restart policy:** If `flatten_active` or `trading_state==REDUCING` → load as `HALTED`, `kill_switch=true`, `flatten_active=false`, emit `flatten.interrupted_restart`.

### 3.2 Event types (EventStore / structured log)

| Event | Payload highlights | Retention |
|---|---|---|
| `safety.kill.trigger` | source, reason, actor | Audit forever (ops retention policy) |
| `safety.kill.clear` / `safety.resume` | confirm, gate_ok | Audit |
| `safety.flatten.request` | campaign_id, source, reason | Audit |
| `safety.flatten.symbol_result` | symbol, qty, ok, error | Audit |
| `safety.flatten.complete` / `.fail` | campaign_id, summary | Audit |
| `safety.gate.pass` / `.reject` | checks[] | Evidence pack |

Optional dedicated tables `kill_events` / `flatten_requests` **not required** for Phase 2B if EventStore + `safety_state` last_* are sufficient; add tables only if query needs appear in 2C.

### 3.3 Confirm tokens (frozen names for 2B)

| Action | Token (proposal) |
|---|---|
| Kill | `KILL_HALT` |
| Flatten | `FLATTEN_NOW` |
| Resume | `RESUME_TRADING` |

---

## 4. Implementation Plan (phased)

### Phase 2B-1 — Safety State Machine

| Field | Content |
|---|---|
| **Modify** | New `safety/state.py`, `store.py`, `events.py`; `Repository.save_safety_state` / `load_safety_state`; factory/pipeline hydrate on boot; wrap `emergency_gate` to write store |
| **Depends** | SCAS FROZEN; Truth COMPLETE |
| **Do not** | Flatten campaign; Gate checklist expansion (minimal: persist only) |
| **Verify** | Unit: transition matrix; restart hydrate HALT retained; incomplete REDUCING → HALTED; no auto NORMAL |
| **Done when** | Persisted Kill/HALT survives process restart in tests; RiskGuard still blocks opens from hydrated ctx |

### Phase 2B-2 — Trading Safety Gate

| Field | Content |
|---|---|
| **Modify** | `safety/gate.py`; `ModeRuntime.check_readiness` delegates Hard checks; persist `gate_last_result`; emit gate events |
| **Depends** | 2B-1 (`kill_armed`, state); Truth `load_execution_truth_state` |
| **Checks** | SCAS §4.3 list (`truth_verified`, `kill_armed`, `kill_inactive`, `trading_state=NORMAL`, `flatten_ready` stub OK until 2B-4, `flatten_idle`, capital, confirm) |
| **Verify** | Promote rejected without Truth / with Kill active / REDUCING; paper Soft vs hard modes |
| **Done when** | Hard Gate cannot PASS with Truth fail or Kill not armed; evidence dump available |

### Phase 2B-3 — Kill Switch

| Field | Content |
|---|---|
| **Modify** | `safety/kill.py`; Admin CLI `kill` / `resume`; confirm tokens; events; keep supervisor + RiskGuard paths |
| **Depends** | 2B-1; Gate (2B-2) for resume re-check |
| **Verify** | Kill → opens rejected, CLOSE allowed; Resume without confirm fails; Resume requires Truth+Gate; restart retains Kill |
| **Done when** | Ops can Kill/Resume via CLI with audit; no silent clear |

### Phase 2B-4 — Emergency Flatten

| Field | Content |
|---|---|
| **Modify** | `safety/flatten.py`, `escalation.py`; OMS/exchange `reduce_only`; cancel open orders in Sync Universe; CLI `flatten`; wire `flatten_ready` Gate smoke |
| **Depends** | 2B-1..3; Truth Sync Universe + venue size |
| **Pipeline** | Lock → Truth sizes → Cancel → Reduce-only closes → per-symbol results → Recon optional call → HALTED |
| **Verify** | Fake exchange campaign tests; reject second concurrent flatten; size unknown → fail no invent; auto only if §5.1; post-flatten stays HALTED |
| **Done when** | Manual flatten drill green on fake/test harness; auto-flatten negative cases covered |

### Phase 2B-5 — Integration Test

| Field | Content |
|---|---|
| **Modify** | Test pack + `docs/hardening/Phase2B_Safety_Verification_Checklist.md` (evidence) |
| **Depends** | 2B-1..4 |
| **Scenarios** | Kill; Resume; Gate reject/pass; Manual Flatten; Restart mid-REDUCING; Bypass attempt (direct open under Kill); Auto-flatten predicate false paths |
| **Done when** | Suite PASS; checklist archived; Change Log entry; Phase 2C Testnet drills may start |

### Suggested order rationale

```text
State+Persist (2B-1) → Gate (2B-2) → Kill CLI (2B-3) → Flatten (2B-4) → Integration (2B-5)
```

Gate before Flatten: Gate can treat `flatten_ready` as “entrypoint importable / stub registered” in 2B-2, then real smoke in 2B-4. Kill CLI after Gate so Resume uses Gate. Flatten last (highest venue risk).

---

## 5. Test Design (summary)

| Layer | Focus |
|---|---|
| Unit | State transitions; predicate §5.1; single-flight lock; Gate checklist matrix |
| Component | RiskGuard + hydrated Safety blocks OPEN, allows CLOSE |
| Integration | CLI kill/flatten/resume; ModeRuntime promote; restart persistence |
| Negative | Invent size forbidden; concurrent flatten; auto-resume absent; skip Truth still forbidden |

Prefer TDD per sub-phase: failing tests first for SCAS acceptance bullets.

---

## 6. Risk Review (prep)

| Risk | Mitigation in plan |
|---|---|
| Safety bypasses Truth | Gate requires `truth_verified`; RiskGuard keeps Truth hits; Flatten uses venue size |
| Flatten mis-touch | Confirm token; single-flight; no auto on manual Kill; size unknown abort |
| Kill lost on restart | `safety_state` persist + hydrate before trading loop |
| Auto-resume after restart | Explicit: never clear Kill on boot; REDUCING → HALTED |
| Duplicate Flatten | Campaign lock in store + in-memory lock |
| Dual writers (emergency_gate vs safety) | Single write path: emergency_gate becomes facade |

**No freeze/design blockers for starting 2B-1.** Residual implementation risks tracked inside 2B-4 (reduceOnly venue flags).

---

## 7. Entry / Exit

| Gate | Condition |
|---|---|
| Start 2B-1 | Prep APPROVED + user `Start Phase 2B-1` |
| Start 2B-2 | 2B-1 Done criteria met |
| … | Sequential |
| Phase 2B Complete | 2B-5 Done → then Phase 2C Testnet Safety Verification |

```text
Phase 2B-0 Preparation = APPROVED
Next command: Start Phase 2B-1 Safety State Machine Implementation
```
