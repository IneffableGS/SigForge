# Risk Control Plane Architecture Specification — SigForge Phase 3A

| Field | Value |
|---|---|
| **Document ID** | SIGFORGE-RCAS-2026-07 |
| **Phase** | 3A — Risk Control Plane Design |
| **Status** | **DESIGN PROPOSED** (Design Review → APPROVED for Phase 3B) |
| **Version** | 0.9 |
| **Date** | 2026-07-25 |
| **Baseline** | `v0.1.0-audit-baseline` |
| **Parent** | [`Production_Architecture_Specification.md`](./Production_Architecture_Specification.md) (**FROZEN**) |
| **Depends on** | Execution Truth COMPLETE · Safety Control Plane COMPLETE (SCAS v1.0) |
| **Branch** | `develop/production-hardening` |
| **Code** | **None in Phase 3A** |
| **Closes (design)** | Audit **P0-1** Daily Loss / DD closed-loop design |

---

## 0. Design Verdict

### Philosophy

```text
Execution Truth (venue fills / positions / verified)
        ↓
   RiskState (authoritative risk snapshot)
        ↓
   Risk Rules (budget & limits)
        ↓
   Safety Action (Kill / Flatten via Safety Plane only)
```

Risk decides **how much** risk is allowed while Safety decides **whether** the system may open risk at all.

### Explicit prohibitions

| Forbidden | Why |
|---|---|
| Risk reads local OMS cache as position truth | Contaminates Truth; Audit P0-1 root cause |
| Risk writes fills / overwrites Truth | Plane violation |
| Risk sets `TradingContext` / HALT bypassing Safety State Machine | Dual latch / silent resume hazard |
| Risk auto-clears Kill / Resume | Safety owns resume |
| Soft L4 RiskAgent as hard veto | Soft only |

### Relationship to existing code

| Existing | Role in Phase 3 |
|---|---|
| `RiskGuard` / `RiskEngine` / `RiskLimits` | **Extend** — consume RiskState; keep as open-path veto |
| `capital_guard` / thin limits | Fold into Exposure / Margin rules |
| `ExecutionStore.daily_pnl_pct` | **Replaced as authority** by EquityEngine → RiskState |
| `CircuitBreaker` | Remains API-fault halt input; may request Safety Kill |
| `safety/KillSwitch` / `EmergencyFlatten` | **Only** action endpoints for HALT / Flatten |

---

## 1. Approaches Considered

| Approach | Description | Verdict |
|---|---|---|
| A. Patch `daily_pnl_pct` only | Keep store key; add writers | Reject — no DD/equity authority; weak P0-1 |
| **B. RiskState + EquityEngine + RuleEngine → Safety** | New Risk snapshot; rules emit actions to Safety | **Adopt** |
| C. New top-level `src/sigforge/risk/` plane | Parallel package tree | Reject — splits L5; prefer `layer5_execution/risk/` |

**Adopted: B** — co-locate under `src/sigforge/layer5_execution/risk/` + `contracts/risk_state.py`.

---

## 2. Architecture

```text
┌─────────────────────────────────────────────────────────────┐
│ Venue (balance, positions, marks)                           │
└───────────────┬─────────────────────────────────────────────┘
                │ Truth-verified sizes / balance fetch
                ▼
┌─────────────────────────────────────────────────────────────┐
│ EquityEngine                                                 │
│  equity, daily_pnl, drawdown, peak, uPnL                     │
└───────────────┬─────────────────────────────────────────────┘
                ▼
┌─────────────────────────────────────────────────────────────┐
│ RiskState Service (persist + query)                          │
│  RiskSnapshot @ t                                            │
└───────────────┬─────────────────────────────────────────────┘
                ▼
┌─────────────────────────────────────────────────────────────┐
│ Risk Rule Engine                                             │
│  ALLOW | WARN | HALT | EMERGENCY                             │
└───────────────┬─────────────────────────────────────────────┘
                │ request only
                ▼
┌─────────────────────────────────────────────────────────────┐
│ Safety Control Plane (Kill / Flatten / Gate / State)         │
└─────────────────────────────────────────────────────────────┘
                ▲
┌───────────────┴─────────────────────────────────────────────┐
│ RiskGuard.pre/post — also DENY OPEN if RiskState breach      │
└─────────────────────────────────────────────────────────────┘
```

---

## 3. Data Flow

### 3.1 Refresh triggers (mandatory)

| Trigger | When |
|---|---|
| Pre-open (RiskGuard.pre) | Every OPEN/ADD/REVERSE |
| Post-fill / after execution | Update uPnL / daily |
| Periodic (testnet/live) | Configurable; default ≤ 60s while positions open |
| Startup / promote | Before Gate / trading loop |
| After Safety Flatten | Force refresh |

### 3.2 Source priority (frozen)

| Field | Primary source | Fallback |
|---|---|---|
| Position exposure | **Venue** `fetch_position_size` (Sync Universe) | None — if unavailable → RiskState `degraded` → fail-closed |
| Equity / balance | Venue wallet/balance USDT | None on hard modes → HALT request |
| Mark price | Venue ticker | Fail field; conservative uPnL=0 only if policy says degrade-to-block-open |
| Realized PnL (day) | Fill ledger **via OMS.record_fill only** (Truth path) | — |
| Unrealized PnL | Venue size × (mark − entry from Truth projection) | Degraded |

**Never:** raw `Repository` open position size alone as exposure truth on testnet/live.

---

## 4. Module Design

### 4.1 RiskState Service

**Location:** `contracts/risk_state.py` + `layer5_execution/risk/state.py` + persist via `Repository.save_risk_state`

**RiskSnapshot fields (v1):**

| Field | Type | Purpose |
|---|---|---|
| `schema_version` | str | Migration |
| `as_of` | ISO8601 | Snapshot time |
| `mode` | str | paper/testnet/live |
| `equity_usdt` | Decimal | Account equity |
| `balance_usdt` | Decimal | Wallet/balance |
| `margin_used_usdt` | Decimal\|null | If venue provides |
| `margin_available_usdt` | Decimal\|null | |
| `position_exposure` | map symbol→signed size | Venue truth |
| `notional_exposure_usdt` | Decimal | Σ \|size\|×mark |
| `realized_pnl_day_usdt` | Decimal | Day realized |
| `unrealized_pnl_usdt` | Decimal | Mark-to-market |
| `daily_pnl_usdt` | Decimal | realized_day + unrealized (policy: include uPnL **ON** for Personal Grade) |
| `daily_pnl_pct` | Decimal | vs day-start equity |
| `drawdown_pct` | Decimal | from peak equity |
| `peak_equity_usdt` | Decimal | Session/day peak (policy below) |
| `day_start_equity_usdt` | Decimal | UTC day boundary |
| `truth_verified` | bool | Copied from Truth (informational) |
| `degraded` | bool | Missing venue inputs |
| `opens_blocked_by_risk` | bool | Rule engine latch |

**Lifecycle:** compute → persist → Guard/Rules read; restart reloads peak/day-start from store.

### 4.2 Equity Engine

**Location:** `layer5_execution/risk/equity.py`

| Concern | Design |
|---|---|
| **Data sources** | Venue balance; venue positions; Truth fill ledger for realized; marks from ticker |
| **Day boundary** | **UTC 00:00** (frozen Personal Grade); persist `day_start_equity` |
| **Peak equity** | Max(equity) since day start (daily DD) **and** rolling peak for session DD — v1 uses **daily peak** for Max DD rule |
| **Persistence** | `risk_state` blob + optional `equity_curve` ring (last N points) in `app_state` |
| **Degraded** | Any hard-mode fetch failure → `degraded=true` → RuleEngine → **HALT** request (fail-closed) |

### 4.3 Risk Rule Engine

**Location:** extend `layer5_execution/risk/rules.py` + `risk/actions.py`

**Verdict enum (frozen):**

| Verdict | Meaning | Safety effect |
|---|---|---|
| `ALLOW` | Within budget | None |
| `WARN` | Soft breach / approaching | Audit + Ops event only (no Kill) |
| `HALT` | Hard breach — stop new risk | `KillSwitch.trigger(source="auto:risk")` |
| `EMERGENCY` | Severe / unrecoverable risk | Kill **and** `EmergencyFlatten.request(source="auto:risk_unrecoverable")` |

**Rules v1 (Personal Production Grade):**

| Rule ID | Input | Breach → |
|---|---|---|
| `DAILY_LOSS` | `daily_pnl_pct` ≤ `−max_daily_loss_pct` | **HALT** (block open + Kill) |
| `MAX_DRAWDOWN` | `drawdown_pct` ≥ `max_drawdown_pct` | **HALT** |
| `POSITION_COUNT` | open symbols count > max | DENY OPEN (ALLOW close) — may WARN then HALT if persistent |
| `POSITION_PCT` | single name vs equity | DENY OPEN |
| `EXPOSURE_NOTIONAL` | total notional vs equity / absolute cap | DENY OPEN / HALT if over hard cap |
| `MARGIN_SAFETY` | margin ratio or liq distance if available; else leverage×buffer proxy | DENY OPEN / HALT |

Config remains `sigforge_risk.yaml` (+ new `max_drawdown_pct`, margin thresholds).

**Open path:** RiskGuard denies OPEN/ADD/REVERSE on any active HALT/EMERGENCY latch or rule DENY; CLOSE/REDUCE always allowed at Risk layer (Safety may still REDUCING).

### 4.4 Stops (Phase 3 scope note)

Protective Stop Loss **productization** is in PAS Phase 3 deliverables, **implemented in Phase 3F (COMPLETE)** after Equity/Daily Loss/DD closed loop (P0-1 first). Delivered: Protector replenishes orphan SL/TP each round; repeated failures (`escalate_after_misses`, default 3) escalate to Safety HALT (`auto:protector`); near-liquidation force-reduce failure escalates to immediate Kill + EmergencyFlatten (`auto:protector_unrecoverable`) via the single `protector_escalation` boundary. Stops consume Truth sizes and escalate to Safety, never invent exits; flag `protector_stops_v0` OFF by default. Evidence: `docs/hardening/Phase3F_Protective_Stops_Report.md`. **P0-3 CLOSED.**

---

## 5. State Model

### 5.1 Risk vs Safety

| Plane | State | Owner |
|---|---|---|
| Safety | NORMAL / HALTED / REDUCING / RECOVERY / EMERGENCY | Safety SM |
| Risk | `opens_blocked_by_risk`, last verdict, degraded | RiskState |

Risk **never** invents Safety NORMAL. Clearing Risk latch after breach still requires Safety Resume procedure if Kill was triggered.

### 5.2 Action mapping

| Risk Verdict | Call |
|---|---|
| ALLOW / WARN | No Safety call |
| HALT | `KillSwitch.trigger(reason=rule_id, source="auto:risk")` |
| EMERGENCY | Kill + `EmergencyFlatten.request(..., source="auto:risk_unrecoverable", confirm optional per SCAS auto prefix)` |

Flatten still uses venue Truth sizes (SCAS). Risk only **requests**.

---

## 6. Safety Integration (non-bypass)

```text
Risk Rule Engine
    │
    ├─► RiskGuard DENY OPEN          (always, in-process)
    │
    └─► KillSwitch / EmergencyFlatten (Safety APIs only)
              │
              └─► SafetyStateMachine persist + Gate
```

**Forbidden:** writing `TradingContext.kill_switch=True` without KillSwitch/Safety store.

---

## 7. Phase 3 Work Breakdown

| Sub-phase | Work | Entry |
|---|---|---|
| **3A** | This design | Current |
| **3B** | RiskState + EquityEngine + persist | `Start Phase 3B` |
| **3C** | Rule Engine Daily Loss + DD + Guard wire | After 3B — **DONE** |
| **3D** | Exposure / Margin + Safety Kill/Flatten hooks | After 3C — **DONE** |
| **3E** | Integration + Testnet Risk drills + close P0-1 tracker | After 3D — **DONE (P0-1 CLOSED)** |

Stops protective exits: **3F** — **COMPLETE** (graded escalation → Safety HALT/EMERGENCY, non-bypassable; P0-3 CLOSED; Phase 3 DONE).

---

## 8. Acceptance Criteria (Phase 3 Complete)

- [x] EquityEngine produces durable RiskState on testnet/live — Phase 3B  
- [x] Daily Loss breach → no new opens + Safety HALT — Phase 3E  
- [x] Max DD breach → no new opens + Safety HALT — Phase 3E  
- [x] Degraded RiskState → fail-closed (no silent allow) — Phase 3E  
- [x] Flatten/Kill only via Safety Plane — actions.py  
- [x] No Truth mutation by Risk — Phase 3E test  
- [x] P0-1 tracker → CLOSED with evidence — Phase3E_Integration_Report.md  
- [x] Testnet risk drill checklist archived — Phase3E_Integration_Report.md §Drill  

---

## 9. Non-Goals (Phase 3)

- Multi-strategy portfolio risk (Phase 7)  
- Institution / multi-venue margin  
- Replacing Safety Gate / Truth  
- Soft L4 RiskAgent hard enforcement  

---

## 10. Deliverables Index

| # | Item | Location |
|---|---|---|
| 1 | Risk Control Plane Architecture Specification | This document |
| 2 | Design Review | `docs/hardening/Phase3A_Risk_Design_Review.md` |
| 3 | Phase 3B entry | APPROVED design + `Start Phase 3B` |

---

## Document Control

| Version | Date | Note |
|---|---|---|
| 0.9 | 2026-07-25 | Design proposed; P0-1 closed-loop design |

```text
Phase 3A Status: DESIGN PROPOSED
Design Gate for Phase 3B: OPEN (pending Start Phase 3B)
```
