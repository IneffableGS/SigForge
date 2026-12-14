# Safety Control Plane Architecture Specification — SigForge Phase 2A

| Field | Value |
|---|---|
| **Document ID** | SIGFORGE-SCAS-2026-07 |
| **Phase** | 2A — Safety Control Plane Design & Architecture Freeze |
| **Status** | **DESIGN FROZEN** |
| **Version** | **1.0** |
| **Date** | 2026-07-25 |
| **Baseline** | `v0.1.0-audit-baseline` |
| **Parent** | [`Production_Architecture_Specification.md`](./Production_Architecture_Specification.md) (**FROZEN**) |
| **Depends on** | Execution Truth Plane = COMPLETE (Phase 1C-R PASS) |
| **Branch** | `develop/production-hardening` |
| **Code** | **None in Phase 2A** |
| **Freeze Review** | [`../history/hardening-2026-07-summary.md`](../history/hardening-2026-07-summary.md)（原 2026-07 评审稿见 tag `pre-refactor-baseline`） |

---

## 0. Design Verdict

### Confirmed policy (user 2026-07-25)

```text
Kill Switch  →  default HALT (block new risk)
Emergency Flatten  →  independent but strongly linked safety action
Trigger Flatten  →  Human Ops  OR  advanced risk events
Auto Emergency Flatten  →  only on unrecoverable Truth/Risk faults (escalation)
```

### Philosophy

```text
Truth Verified is necessary, not sufficient, for Live
        ↓
Safety Plane decides whether the system may open risk
        ↓
Kill = stop opening risk (HALT)
Flatten = reduce/close exposure (separate command path)
Gate = refuse admission/promotion when Safety not armed
```

### Explicit prohibitions

| Forbidden | Why |
|---|---|
| Kill silently equals flatten | Mis-touch cost too high |
| Flatten invents fills / overwrites Truth | Contaminates Phase 1 Truth |
| Gate checklist theater without Kill armed | Fake readiness |
| Quiet auto-resume from HALT | Recovery must be explicit |
| Implementing Daily Loss / DD / Stops in Phase 2 | Belongs to Risk Plane (Phase 3) |
| Auto-flatten when position size unknown | Would invent risk; Ops-only |
| Concurrent overlapping flatten campaigns | Double-submit hazard |

---

## 1. Approaches Considered

| Approach | Kill behavior | Flatten | Verdict |
|---|---|---|---|
| A. Halt-only | HALT only | Out of Phase 2 | Reject — cannot demonstrate emergency exit |
| **B. Halt + callable Flatten** | HALT default | Explicit Ops / risk-event; optional auto on unrecoverable | **Adopt** |
| C. Auto-flatten on every Kill | HALT + immediate flatten all | Always | Reject — too aggressive for Personal Grade |

**Adopted: B + escalation clause** (auto flatten only for unrecoverable Truth/Risk faults).

---

## 2. Safety Plane Components

| Component | Role |
|---|---|
| **Trading Safety Layer** | Safe-state machine; block-open / allow CLOSE·REDUCE·RECOVERY |
| **Kill Switch** | Enter HALT; persist; audit; block OPEN/ADD/REVERSE |
| **Emergency Flatten** | Controlled reduce/close path using Truth sizes; fail-closed on submit failure |
| **Live Safety Gate** | Machine checklist for promote / Live enable |
| **Safety Persistence** | kill armed/active, trading_state, last flatten result, gate evidence |
| **Safety Audit Log** | Who/what/when/why for Kill, Flatten, Gate, Resume |
| **Safety Event Emit** | Minimum structured log/file events (Phase 4 Ops consumes later) |

---

## 3. State Model

### 3.1 Dual block-open channels (frozen)

| Channel | Owner | Meaning |
|---|---|---|
| **Truth opens_blocked** | Execution Truth Plane | `Truth Verified == false` or Sev-1 / UNKNOWN |
| **Safety HALT** | Safety Plane | `kill_switch == true` → `trading_state == HALTED` (or REDUCING under flatten) |

**Opens allowed only if BOTH clear:** Truth Verified **and** Safety not blocking opens.

### 3.2 TradingState (reuse)

```text
NORMAL     — opens allowed only if Truth Verified (+ later Risk)
REDUCING   — flatten campaign active; opens blocked; CLOSE/REDUCE allowed
HALTED     — Kill active; opens blocked; CLOSE/REDUCE/RECOVERY policy as below
```

### 3.3 Kill Switch

```text
arm()     — Kill capability present & persistable (Gate checks "Kill-armed")
trigger() — kill_switch=true → trading_state=HALTED → audit + event emit
clear()   — only via explicit resume procedure (never implicit)
```

**Defaults (frozen):**

| Mode | `kill_armed` | Notes |
|---|---|---|
| paper | Soft (recommended ON) | Gate soft on paper |
| testnet / live | **Must be ON** before Gate PASS | Hard |

**On trigger (default):**

- `OPEN / ADD / REVERSE` → **reject**
- `CLOSE / REDUCE` → **allow** (manual/ops risk reduction without full flatten engine)
- `RECOVERY` Truth path → **allow**
- **Does not** auto-submit flatten orders

**Authority:** `trigger` / `clear` require explicit confirm tokens (same discipline as mode promote).

### 3.4 Emergency Flatten

#### Pipeline (frozen order)

```text
1. Acquire single-flight flatten lock (reject if campaign already active)
2. Audit request(source, reason, mode)
3. Resolve sizes from Truth (venue + projection); if unknown → FAIL (no invent)
4. Cancel open orders in Sync Universe (best-effort complete; hard-fail if cancel API fatal)
5. Set trading_state = REDUCING; keep kill_switch=true if already killed
   (if not killed: kill_switch may stay false during Ops-only flatten,
    but opens remain blocked while REDUCING)
6. Submit reduce-only close intents per non-zero Sync Universe symbol
7. Record per-symbol success/failure; emit events
8. On campaign end:
     - if kill_switch was/is true → trading_state = HALTED
     - else if any hard failure → trading_state = HALTED + kill_switch=true (fail-closed escalate)
     - else if all flat + Truth re-verify path available → trading_state = HALTED still recommended
       until explicit resume (Personal Grade default: stay blocked after emergency exit)
9. Release flatten lock
```

#### Size & order policy (frozen)

| Rule | Value |
|---|---|
| Qty source | Truth Sync / venue position size only |
| Wallet balance as size | **FORBIDDEN** |
| Default close style | Reduce-only market / IOC (venue-supported) |
| Limit flatten | Out of Phase 2B MVP (may add later without changing Kill model) |
| Hedge / unsupported mode | Inherit Truth freeze — unsupported → no flatten invent; HALT + Ops |
| Partial symbol success | Not success; opens stay blocked |

#### Sources (allowed)

| Source | Auto? | Notes |
|---|---|---|
| `ops_manual` | No | Human Ops CLI/API with confirm token |
| `risk_event` | Configured | Advanced risk events (Phase 3 wires concrete events) |
| `truth_unrecoverable` | Yes | Escalation — §5 |
| `risk_unrecoverable` | Yes | Escalation — Phase 3 defines; Phase 2 reserves hook |

### 3.5 Resume (explicit)

```text
Resume from HALT / post-flatten block requires ALL:
  - explicit confirm token
  - Truth Verified == true
  - kill_switch cleared by same procedure
  - trading_state → NORMAL only after Gate re-check PASS for target mode
  - no active flatten campaign
  - audit + event emit
```

No timer-based or silent resume.

---

## 4. Live Safety Gate

### 4.1 Purpose

Refuse promotion / Live enable when Safety or Truth preconditions fail.

### 4.2 Soft vs Hard

| Mode | Gate |
|---|---|
| paper | Soft (may warn; no Live capital) |
| testnet → live promote | **Hard** — fail any = REJECT |

### 4.3 Gate v1 checklist (Hard)

| Check ID | Requirement |
|---|---|
| `mode_target` | Adjacent promote only (existing mode_runtime discipline) |
| `api_keys` | Configured for target |
| `truth_verified` | Execution Truth Verified == true |
| `kill_armed` | Kill Switch capability ON + state persistable |
| `kill_inactive` | kill_switch currently **false** |
| `trading_state` | `NORMAL` only (not HALTED / REDUCING) |
| `flatten_ready` | Emergency Flatten entrypoint wired / callable (smoke) |
| `flatten_idle` | No active flatten campaign |
| `risk_config_present` | Capital / risk config present (Phase 3 enforces values) |
| `capital_limits` | min/max bounds valid (existing) |
| `confirm` | Explicit confirm token |

**Fail any → Gate REJECT (no warn-and-continue).**

### 4.4 Relationship to Truth

```text
Truth Verified  ──required──►  Live Safety Gate
Kill armed      ──required──►  Live Safety Gate
Flatten ready   ──required──►  Live Safety Gate
```

Gate **checks**; Kill/Flatten **implement** safe-state.

---

## 5. Escalation: Auto Emergency Flatten

### 5.1 Predicate `truth_unrecoverable` (frozen for Phase 2)

Auto Emergency Flatten **MAY** run only when **ALL** hold:

1. `Truth Verified == false`
2. **Known non-zero exposure**: at least one Sync Universe symbol has venue position size ≠ 0 (authoritative size available)
3. **Recovery exhausted**: full Truth startup/recovery path has been attempted and still Sev-1 / FAILED / MISMATCH (implementation: ≥1 complete failed recovery cycle after detection; no infinite silent retry)
4. Fault class is not “size unknown / ambiguous source” (that class → HALT + Ops only, **no** auto-flatten)

If (2) fails (size unknown): **Kill/HALT + alert + require Ops** — never invent qty.

### 5.2 When auto-flatten MAY / MUST NOT

| Class | Auto Flatten |
|---|---|
| `truth_unrecoverable` (§5.1 true) | **YES** (Phase 2) |
| `risk_unrecoverable` | Hook only in Phase 2; Phase 3 wires |
| Transient Truth/API errors (timeout, one-shot) | **NO** — block-open / Truth HALT only |
| Manual Kill without flatten request | **NO** — HALT only |
| Size unknown / wallet-vs-position ambiguous | **NO** — HALT + Ops |

### 5.3 Auto-flatten guards

1. Same pipeline as §3.4 (cancel → reduce-only → audit)
2. Every attempt audited + event emit
3. Partial flatten success ≠ clear Kill
4. After auto-flatten → `kill_switch=true`, `trading_state=HALTED` until explicit resume
5. Single-flight lock applies

---

## 6. Trading Safety Layer (block-open matrix)

| State | OPEN/ADD/REVERSE | CLOSE/REDUCE | RECOVERY | Flatten engine |
|---|---|---|---|---|
| NORMAL + Truth Verified | Allow* | Allow | Allow | Idle |
| NORMAL + Truth not verified | Deny | Allow | Allow | Idle |
| REDUCING | Deny | Allow | Allow | Active (single-flight) |
| HALTED | Deny | Allow | Allow | Idle unless requested |

\* Later Risk Plane may still deny.  
\* If Truth opens_blocked OR kill_switch → Deny opens regardless of NORMAL label inconsistency (implementation must treat channels as OR-deny).

---

## 7. Persistence & Audit

### Must persist

| State | Notes |
|---|---|
| `kill_switch` | boolean |
| `kill_armed` | capability flag for Gate |
| `trading_state` | NORMAL/REDUCING/HALTED |
| `flatten_campaign_id` / active flag | single-flight |
| `last_kill_event` | ts, source, reason, actor |
| `last_flatten_event` | ts, source, reason, per-symbol results |
| `gate_last_result` | checks + ok |

### Restart

- Reload Kill/HALT → remain blocked  
- Do not auto-clear Kill  
- Do not auto-resume REDUCING mid-campaign as success — treat incomplete campaign as HALTED + reopen Ops review  
- Re-run Truth startup before any resume  

### Minimum event emit (Phase 2)

Structured records for: `kill.trigger`, `kill.clear`, `flatten.request`, `flatten.symbol_result`, `flatten.complete`, `flatten.fail`, `gate.reject`, `gate.pass`, `resume`.  
Phase 4 Ops Plane may subscribe; Phase 2 must not depend on full alerting stack.

---

## 8. Dependency on Execution Truth

| Safety capability | Truth dependency |
|---|---|
| Kill Switch | Durable state; block-open independent of strategy |
| Live Safety Gate | `truth_verified` hard check |
| Emergency Flatten | Venue+projection sizes; Sync Universe; no wallet-as-position |
| Auto-flatten escalation | `truth_unrecoverable` predicate (§5.1) |

**Phase 2B must not weaken Phase 1 skip-forbid / recon SEV-1 contracts.**

---

## 9. Phase 2 Work Breakdown

| Sub-phase | Work | Status |
|---|---|---|
| **2A** | This design / freeze | **FROZEN** |
| **2B** | Implementation on hardening branch | After `Start Phase 2B` |
| **2C** | Testnet Safety Verification | After 2B |

---

## 10. Acceptance Criteria (Phase 2 Complete)

### Functional

- [ ] Kill → HALT; opens rejected; CLOSE/REDUCE still possible  
- [ ] Flatten callable by Ops with confirm; cancel-open then Truth sizes; audited  
- [ ] Auto-flatten only when `truth_unrecoverable` (§5.1); never when size unknown  
- [ ] Live Safety Gate rejects when Truth fail / Kill not armed / Kill active / Flatten not ready / REDUCING  
- [ ] Single-flight flatten (second request rejected or queued-as-reject)

### Safety

- [ ] No silent resume  
- [ ] No invent-fills / invent-qty flatten  
- [ ] Fail Closed on flatten submit failure (stay blocked + event)  
- [ ] Post-emergency remain HALTED until explicit resume  

### Verification

- [ ] Testnet drills: Kill, Resume, Manual Flatten, Gate reject/pass, auto-flatten predicate negative cases  
- [ ] Evidence checklist archived  

---

## 11. Non-Goals (Phase 2)

- Daily Loss / Drawdown / Equity Service logic (Phase 3)  
- Stop Loss protective exits productization (Phase 3)  
- Full Ops monitoring plane (Phase 4)  
- Multi-strategy / portfolio kill (Phase 7)  
- Institution / Multi-Venue  
- Limit-order flatten strategies  

Phase 2 Gate may **check presence** of risk/capital config without implementing Risk Plane.

---

## 12. Deliverables Index

| # | Item | Location |
|---|---|---|
| 1 | Safety Control Plane Architecture Specification | This document (**FROZEN** v1.0) |
| 2 | Kill / Flatten / Gate / Safety Layer contracts | §2–§6 |
| 3 | Escalation policy | §5 |
| 4 | Acceptance Criteria | §10 |
| 5 | Phase 2B entry condition | Freeze approved + `Start Phase 2B` |

---

## Document Control

| Version | Date | Note |
|---|---|---|
| 0.1 | 2026-07-25 | Design proposed; policy B + escalation confirmed |
| **1.0** | **2026-07-25** | **DESIGN FROZEN** after Freeze Review amendments |

```text
Phase 2A Status: DESIGN FROZEN (SCAS v1.0)
Phase 2B design gate: OPEN
Phase 2B implementation: NOT STARTED (await Start Phase 2B)
```
