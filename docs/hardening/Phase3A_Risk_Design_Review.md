# Phase 3A — Risk Control Plane Design Review

| Field | Value |
|---|---|
| **Date** | 2026-07-25 |
| **Spec** | `docs/architecture/Risk_Control_Plane_Architecture_Specification.md` |
| **Pre-status** | DESIGN PROPOSED |
| **Post-status** | **APPROVED** for Phase 3B entry |
| **Code changes** | **NONE** |

---

## Executive Decision

Risk Plane design is complete enough to implement RiskState/EquityEngine without violating Truth or Safety boundaries. Closes **design** of Audit **P0-1** (implementation remains 3B–3E).

```text
Phase 3A Risk Architecture = APPROVED
Next:
Phase 3B RiskState Implementation
```

---

## Review Checklist

| Item | Result |
|---|---|
| Architecture / data flow | **PASS** |
| RiskState model | **PASS** |
| EquityEngine sources & day boundary | **PASS** (UTC day; daily peak DD v1) |
| Rule verdicts ALLOW/WARN/HALT/EMERGENCY | **PASS** |
| Safety integration non-bypass | **PASS** |
| Truth dependency explicit | **PASS** |
| P0-1 closed-loop design | **PASS** |
| Stops scoped (after P0-1) | **PASS** |
| Non-goals clear | **PASS** |

---

## Gap Analysis (from codebase → design)

| Gap | Design answer |
|---|---|
| `daily_pnl_pct` unread/unwritten in prod | EquityEngine owns daily PnL → RiskState |
| No drawdown | `drawdown_pct` + `peak_equity` in RiskState |
| No Kill on breach | HALT/EMERGENCY → KillSwitch / Flatten APIs |
| Cache position risk | Forbidden; venue + Truth fills only |
| Exposure thin/LIVE only | EXPOSURE_NOTIONAL rule in Rule Engine |

---

## Final Questions

### 1. Risk Architecture 是否完整？

**YES**（Phase 3 scope: Equity · Daily Loss · DD · Exposure · Margin · Safety linkage; Stops reserved wave）

### 2. 是否解决 Audit P0-1？

**YES at design level** — Daily Loss + DD + Kill/Flatten closed-loop specified. Tracker closes after 3E evidence.

### 3. 是否依赖 Execution Truth？

**YES (HARD)** — positions/fills from Truth path; Risk never invents fills.

### 4. 是否允许进入 Phase 3B Implementation？

**YES** — after explicit `Start Phase 3B RiskState Implementation`.

---

## Residual (accepted)

- Live margin fields vary by venue API — Margin rule may use leverage proxy until fields available  
- Stops not in 3B — do not block P0-1 close  
- Ops Testnet Risk drill in 3E  

---

## Non-Actions

- No RiskState / Equity / Rules code  
- No Truth / OMS / Safety contract changes in 3A  
