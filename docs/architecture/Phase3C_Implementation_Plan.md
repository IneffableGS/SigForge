# Phase 3C Implementation Plan — Risk Rule Engine

| Field | Value |
|---|---|
| **Document ID** | SIGFORGE-P3C-PLAN-2026-07 |
| **Phase** | 3C-0 — Implementation Preparation |
| **Status** | **PROPOSED** (prep; await `Start Phase 3C-1`) |
| **Date** | 2026-07-26 |
| **Canonical design** | [`Risk_Control_Plane_Architecture_Specification.md`](./Risk_Control_Plane_Architecture_Specification.md) (RCAS §4.3 / §5 / §7) |
| **Depends on** | Execution Truth **DONE** · Safety Control Plane **DONE** · Phase 3B RiskState **DONE** |
| **Branch** | `develop/production-hardening` |
| **Issue** | P0-1 Daily Loss / Drawdown closed-loop |
| **Code in 3C-0** | **NONE** |

---

## 0. Scope & Rules

### In scope (3C-1 … 3C-4)

Rule Engine verdict model (`ALLOW / WARN / HALT / EMERGENCY`) · `DAILY_LOSS` + `MAX_DRAWDOWN` rules · drawdown/peak fields in RiskState · degraded fail-closed → HALT · RiskGuard open-path DENY wiring · Safety Kill request on HALT · unit + component tests.

### Out of scope (deferred)

- Exposure / Margin / Position-count rules → **Phase 3D**
- Protective Stops → **Phase 3F**
- Testnet risk drills + P0-1 tracker close → **Phase 3E**
- Ops alerting plane (Phase 4); multi-strategy portfolio risk (Phase 7)

### Hard rules (from RCAS)

```text
Risk decides HOW MUCH; Safety decides WHETHER.
HALT/EMERGENCY act ONLY via KillSwitch / EmergencyFlatten (Safety APIs).
Risk NEVER writes fills, NEVER sets TradingContext.kill_switch directly,
NEVER auto-clears Kill / auto-resumes. Degraded RiskState => fail-closed.
Positions/equity from Truth + venue only; no local OMS cache size.
```

---

## 1. Repository Analysis

### 1.1 Capability map

| Area | Current (Phase 3B) | Gap vs RCAS §4.3 | 3C action |
|---|---|---|---|
| **RiskState** | `RiskStateService.refresh()` → `RiskSnapshot` with `daily_pnl_pct`, `trusted`, `degraded` | **No `drawdown_pct` / `peak_equity`** fields | Add drawdown+peak to `EquityEngine` + `RiskSnapshot` (3C-1) |
| **Rule Engine** | `risk/rules.py` (pre/post/trading-state RuleHits) | No `RiskVerdict` enum; no `DAILY_LOSS` / `MAX_DRAWDOWN` rule consuming RiskState | New `risk/risk_rules.py` + `risk/actions.py` (3C-2) |
| **Open-path veto** | `RiskGuard.pre()` OR-denies kill/truth/gate | Does not consume Rule Engine verdict | Wire verdict DENY into `RiskGuard.pre` (3C-3) |
| **Safety action** | `KillSwitch.trigger/arm/resume`; `EmergencyFlatten.request` | Not called from Risk on breach | HALT → `KillSwitch.trigger(source="auto:risk")` (3C-3) |
| **Config** | `sigforge_risk.yaml`: `max_daily_loss_pct: 0.03` | No `max_drawdown_pct` | Add `max_drawdown_pct` (+ soak_testnet variant) (3C-1) |
| **Persistence** | `Repository.save/load_risk_state` | No verdict/latch persisted | Persist `last_verdict` + `opens_blocked_by_risk` in risk_state blob (3C-2) |

### 1.2 Key existing hooks (reuse)

| Symbol | Path | Role in 3C |
|---|---|---|
| `RiskStateService.refresh` | `layer5_execution/risk_state/service.py` | Snapshot producer (input to rules) |
| `RiskSnapshot` | `layer5_execution/risk_state/snapshot.py` | Extend with `drawdown_pct` / `peak_equity_usdt` |
| `EquityEngine.compute` | `layer5_execution/risk_state/equity.py` | Compute peak + drawdown |
| `RiskGuard.pre` | `layer5_execution/risk/guard.py` | Open-path DENY injection point |
| `KillSwitch.trigger` | `layer5_execution/safety/kill.py` | HALT action endpoint |
| `EmergencyFlatten.request` | `layer5_execution/safety/flatten.py` | EMERGENCY action endpoint (used sparingly in 3C) |
| `Repository.save_risk_state` | `persistence/repository.py` | Persist verdict/latch |

### 1.3 Recommended new modules

```text
src/sigforge/layer5_execution/risk/
  risk_rules.py     # RiskVerdict enum + DAILY_LOSS / MAX_DRAWDOWN evaluators over RiskSnapshot
  actions.py        # verdict -> Safety request mapping (HALT->Kill, EMERGENCY->Kill+Flatten)
```

**Rationale:** Keep RiskState (data) and Rule Engine (policy) separate; co-locate rules with the existing `risk/` veto stack. `actions.py` is the only module allowed to call Safety APIs, keeping the non-bypass boundary auditable.

**Rejected:** extending `rules.py` in place (mixes trading-state RuleHits with Plane verdicts); a new top-level `risk/` package (RCAS Approach C — rejected).

---

## 2. Verdict & Action Mapping (frozen from RCAS)

| Verdict | Trigger (v1) | RiskGuard open path | Safety call |
|---|---|---|---|
| `ALLOW` | within budget | allow | none |
| `WARN` | approaching threshold (soft) | allow | audit/ops event only |
| `HALT` | `daily_pnl_pct ≤ −max_daily_loss_pct` **or** `drawdown_pct ≥ max_drawdown_pct` **or** `degraded` | DENY OPEN/ADD/REVERSE; CLOSE/REDUCE allowed | `KillSwitch.trigger(reason=rule_id, source="auto:risk")` |
| `EMERGENCY` | severe/unrecoverable (reserve; e.g. equity untrusted + breach) | DENY OPEN | Kill + `EmergencyFlatten.request(source="auto:risk_unrecoverable")` |

Risk only **requests**; Safety State Machine owns HALTED/resume. Clearing a Risk latch after breach still requires Safety Resume if Kill fired.

---

## 3. Implementation Plan (phased)

### Phase 3C-1 — RiskState drawdown + config

| Field | Content |
|---|---|
| **Modify** | `EquityEngine` compute `peak_equity` (daily) + `drawdown_pct`; add fields to `RiskSnapshot` (+ `to_dict`/`from_dict`); `sigforge_risk.yaml` + `soak_testnet/sigforge_risk.yaml` add `max_drawdown_pct` |
| **Do not** | Touch Truth; no rule enforcement yet |
| **Verify (TDD)** | Peak/drawdown from a synthetic equity series; UTC-day peak reset; degraded snapshot keeps `drawdown_pct=0` + `degraded=true`; round-trip persist |
| **Done when** | RiskSnapshot durably carries `drawdown_pct` + `peak_equity_usdt` on testnet path |

### Phase 3C-2 — Rule Engine (Daily Loss + Max DD)

| Field | Content |
|---|---|
| **Modify** | New `risk/risk_rules.py`: `RiskVerdict` enum + `evaluate(snapshot, config) -> RiskDecision(verdict, rule_id, reason)`; persist `last_verdict` + `opens_blocked_by_risk` via `save_risk_state` |
| **Depends** | 3C-1 fields |
| **Verify (TDD)** | Daily loss at/over threshold → HALT; drawdown at/over → HALT; degraded → HALT (fail-closed); within budget → ALLOW; near-threshold → WARN; boundary `==` cases explicit |
| **Done when** | Pure function maps every RCAS §4.3 v1 case to correct verdict; no Safety/Guard coupling yet |

### Phase 3C-3 — Guard wire + Safety action

| Field | Content |
|---|---|
| **Modify** | `risk/actions.py` (verdict → Safety request); `RiskGuard.pre` consumes latest RiskDecision → DENY OPEN on HALT/EMERGENCY latch; HALT → `KillSwitch.trigger(source="auto:risk")`; CLOSE/REDUCE never blocked at Risk layer |
| **Depends** | 3C-2; Safety `KillSwitch` (Phase 2B) |
| **Do not** | Write `TradingContext.kill_switch` directly; auto-clear Kill; block CLOSE |
| **Verify** | Component: breach → RiskGuard denies OPEN, allows CLOSE, Kill fired exactly once (idempotent on repeat); ALLOW → open proceeds; EMERGENCY → Kill + Flatten.request called |
| **Done when** | Breach path is non-bypassable through the normal open pipeline and lands in Safety HALTED |

### Phase 3C-4 — Integration + report

| Field | Content |
|---|---|
| **Modify** | Integration test pack; `docs/hardening/Phase3C_RiskRule_Verification_Report.md`; Change Log row; RCAS §7 / tracker status |
| **Depends** | 3C-1..3 |
| **Scenarios** | Daily-loss breach → no new opens + Safety HALT; Max-DD breach → HALT; degraded RiskState → fail-closed; Kill only via Safety; no Truth mutation; bypass attempt (direct OPEN under breach) rejected |
| **Done when** | Suite PASS; report archived; **3C acceptance met** → Phase 3D (Exposure/Margin) may start. P0-1 tracker closes in **3E**, not here. |

### Order rationale

```text
Data fields (3C-1) → pure Rule Engine (3C-2) → Guard/Safety wiring (3C-3) → Integration (3C-4)
```

Pure evaluator before wiring keeps verdict logic unit-testable and Safety side-effects isolated to `actions.py`.

---

## 4. Test Design (summary)

| Layer | Focus |
|---|---|
| Unit | drawdown/peak math; verdict boundaries; degraded fail-closed |
| Component | `RiskGuard.pre` DENY OPEN / ALLOW CLOSE under breach; Kill fired once |
| Integration | breach → HALT end-to-end; restart retains HALTED (Safety hydrate); bypass rejected |
| Negative | no Truth mutation; no direct `kill_switch` write; CLOSE never blocked; auto-resume absent |

TDD per sub-phase: write failing tests against RCAS §8 acceptance bullets first.

---

## 5. Risk Review (prep)

| Risk | Mitigation |
|---|---|
| Risk bypasses Safety | HALT acts only via `KillSwitch.trigger`; `actions.py` sole Safety caller |
| Degraded snapshot silently allows | `degraded=true` → HALT verdict (fail-closed) |
| Double Kill / flapping | `KillSwitch` idempotent; verdict latch persisted; WARN never calls Kill |
| Blocking CLOSE (trap positions) | Rule layer denies only OPEN/ADD/REVERSE |
| Drawdown peak drift across restart | peak persisted in risk_state blob; UTC-day reset rule tested |
| Config missing `max_drawdown_pct` | loader default + fail-closed if unreadable in hard mode |

**No design blockers** — RCAS §4.3/§5 already froze verdict + action mapping.

---

## 6. Entry / Exit

| Gate | Condition |
|---|---|
| Start 3C-1 | Prep reviewed + user `Start Phase 3C-1` |
| Start 3C-2/3/4 | Prior sub-phase Done criteria met |
| Phase 3C Complete | 3C-4 PASS → Phase 3D Exposure/Margin |
| P0-1 CLOSED | Deferred to Phase 3E (integration + testnet drills) |

```text
Phase 3C-0 Preparation = PROPOSED
Next command: Start Phase 3C-1 RiskState Drawdown + Config
```
