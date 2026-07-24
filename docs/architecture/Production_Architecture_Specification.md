# SigForge Production Architecture Specification

| Field | Value |
|---|---|
| **Document ID** | SIGFORGE-PAS-2026-07 |
| **Status** | **FROZEN** |
| **Freeze Date** | 2026-07-25 |
| **Phase** | 0.8 Production Architecture Freeze |
| **Baseline** | `v0.1.0-audit-baseline` (`f41b7c1`) |
| **Branch** | `develop/production-hardening` |
| **Authority** | This document is the **canonical** Production Architecture contract for Hardening |
| **Supersedes (for production hardening scope)** | Ad-hoc Phase mapping in Audit Solutions; Roadmap v1 Phase 1–6; Tracker Phase column prior to Freeze |

**Related freeze pack**

- Conflict review: [`../hardening/Documentation_Conflict_Review_Report.md`](../hardening/Documentation_Conflict_Review_Report.md)
- Freeze confirmation: [`../hardening/Architecture_Freeze_Confirmation.md`](../hardening/Architecture_Freeze_Confirmation.md)
- Roadmap detail: [`../hardening/Production_Hardening_Roadmap_v2.md`](../hardening/Production_Hardening_Roadmap_v2.md)
- Prior review: [`../hardening/Production_Architecture_Review.md`](../hardening/Production_Architecture_Review.md)

---

# Chapter 1 — Production Grade Definition

## 1.1 Maturity Ladder (FROZEN)

| Grade | Definition | Capital Policy |
|---|---|---|
| **MVP** | 主链路可运行；安全/真相/风控闭环可被旁路或未强制证明 | 禁止真实资金 |
| **Production Candidate** | Testnet/Shadow 可连续；关键能力已接线；强制闭环与验收未完成 | Paper / Shadow / Testnet only |
| **Personal Production Grade** | 单账户、单主 Venue（Binance）、Native OMS；Truth/Safety/Risk/Ops fail-closed 可证明 | Small Capital Live，受 Gate 与限额约束 |
| **Small Prop Desk Grade** | 在 Personal Grade 之上：多策略隔离、组合风控、资金配额 | Small fund scale；仍单账户/单主 Venue |
| **Institution Grade** | **OUT OF SCOPE**（见 Chapter 9） | — |

## 1.2 Current State (FROZEN assessment)

SigForge **as of audit baseline** is assessed as:

> **MVP → Production Candidate transition**  
> （能力面宽、部分 Candidate 特征已具备；生产强制闭环未闭合。）

**Audit report wording “Production Candidate”** is retained as a **optimistic label for capability breadth**, but **governance maturity** for Hardening uses the ladder above. Canonical freeze statement:

- **Not** Personal Production Grade  
- **Not** ready for ungated real capital  
- **YES** candidate for Plane-based Hardening starting at Phase 1 (Truth) **after** this Freeze

## 1.3 Target Definitions (FROZEN)

### 180 Days — Personal Production Grade Quant Trading System

- Crypto · Single Account · Single Venue (Binance) · Native OMS  
- Strong Fail-Closed  
- Production Grade Risk Control  
- Production Grade Operational Reliability  
- Small Capital Live Trading（gated）

### 365 Days — Small Prop Desk Quant Trading System

- Multi Strategy · Portfolio Risk · Capital Allocation · Strategy Isolation  
- Still **not** Institution / Multi-Venue / Multi-Book

---

# Chapter 2 — Trading Planes Architecture

## 2.1 Philosophy (FROZEN)

Production hardening **MUST** follow:

```text
Truth Plane
    ↓
Safety Plane
    ↓
Risk Plane
    ↓
Operations Plane
    ↓
Research Plane
    ↓
Validation Plane
    ↓
(Prop Desk Evolution — Year-1 extension)
```

## 2.2 Forbidden Approach (FROZEN)

```text
P0 Issue Driven Development
```

Forbidden:

- One-issue-one-fix waterfall as the planning unit  
- Module-level scatter fixes without plane contracts  
- Changing architecture mid-implementation without Freeze amendment  
- “Edge-develop, edge-redesign”

P0 IDs remain **tracking labels** inside Planes — they are **not** the delivery architecture.

## 2.3 Plane Inventory (FROZEN)

| Phase | Plane | Core Capabilities |
|---|---|---|
| **1** | Execution Truth Plane | Fill Confirmation · Fill Truth · Position Sync · Startup Recovery · State Persistence · Reconciliation |
| **2** | Safety Control Plane | Kill Switch · Emergency Flatten · Live Safety Gate · Trading Safety Layer (block-open / safe-state) |
| **3** | Risk Control Plane | Equity Service · Daily Loss Protection · Drawdown Control · Exposure Control · Stop Loss Protection |
| **4** | Operational Reliability Plane | Monitoring · Alerting · Health Score · Dashboard · Incident Management · Operational Status |
| **5** | Research Trust Plane | Event-Driven Backtest · Walk Forward · Robustness · Monte Carlo · Research Pipeline honesty |
| **6** | Small Capital Validation Plane | Testnet Validation · Shadow Trading · Small Capital Trading · Capital Scaling Validation |
| **7** | Prop Desk Evolution | Portfolio Risk · Multi Strategy · Capital Allocation · Strategy Isolation |

---

# Chapter 3 — System Architecture Blueprint

## 3.1 Runtime Trading Path (Personal Grade)

```text
Signal / TradeIntent
        │
        ▼
 Live Safety Gate  ───────────────────────────────┐
        │ PASS                                    │ FAIL → reject / safe-state
        ▼                                         │
 Risk Layer (pre-trade)                           │
        │                                         │
        ▼                                         │
 Sizing Layer (equity-based, thin-capital clamp)  │
        │                                         │
        ▼                                         │
 Execution Layer (EMS-lite + OMS lifecycle)       │
        │                                         │
        ▼                                         │
 Venue (Binance)                                  │
        │                                         │
        ▼                                         │
 Fill Confirmation / Fill Truth                   │
        │                                         │
        ▼                                         │
 Reconciliation                                   │
        │                                         │
        ▼                                         │
 Position Projection (OMS)                        │
        │                                         │
        ├──────────────┬──────────────────────────┤
        ▼              ▼                          ▼
 Risk Monitoring  Portfolio Monitoring   Operational Monitoring
```

## 3.2 Control Surfaces

| Surface | Authority |
|---|---|
| **Truth Plane** | What positions/fills/orders are true vs Venue |
| **Safety Plane** | Whether the system may open risk at all |
| **Risk Plane** | How much risk is allowed while Safety allows trading |
| **Ops Plane** | Whether humans/machines can detect and respond to faults |
| **Research Plane** | Whether research claims may justify capital decisions |
| **Validation Plane** | Whether real capital (small) is permitted under evidence |

## 3.3 Core Module Boundaries (Personal Grade)

| Module | In-scope duty | Out-of-scope |
|---|---|---|
| OMS | Order lifecycle authority; accepted ≠ filled | Venue truth replacement |
| EMS-lite | Idempotent submit/retry; reduce-only / protective orders | Multi-venue routing |
| Position Manager | Fill projection + Sync validation | Wallet-balance-as-position |
| Risk Engine / Plane | Pre-trade + continuous limits tied to Equity | Soft advisory-only “risk opinions” as hard control |
| Kill / Flatten | Account-level safe-state & emergency reduce | Strategy “soft pause” only |
| Backtest | Honest simulation contract | Silent Live equivalence claims |

---

# Chapter 4 — Module Dependency Analysis

## 4.1 Hard Dependencies (FROZEN)

```text
Truth Plane
    │ required by
    ├── Safety Plane (Gate must observe Truth-OK; Flatten needs position truth)
    ├── Risk Plane (Equity/PnL/exposure need trusted positions & fills)
    ├── Ops Plane (alerts on sync/reconcile failures)
    └── Validation Plane (cannot validate Live without Truth)

Safety Plane
    │ required by
    ├── Risk Plane (Daily Loss / DD need Kill/Flatten convergence)
    └── Validation Plane (Live requires Gate + Kill armed)

Risk Plane
    │ required by
    └── Validation Plane / Capital Scaling (limits must be enforceable)

Ops Plane
    │ required by
    └── Validation Plane (unguarded Live without alerting is forbidden)

Research Plane
    │ required by
    └── Capital Scaling above minimal small-capital validation
        (minimum disclosure required even for first small capital)
```

## 4.2 Dependency Matrix

| Consumer → Dependency | Truth | Safety | Risk | Ops | Research |
|---|---|---|---|---|---|
| Safety | **HARD** | — | soft (cfg present) | soft | — |
| Risk | **HARD** | **HARD** (halt path) | — | soft | — |
| Ops | observes | observes | observes | — | — |
| Validation (Small Capital) | **HARD** | **HARD** | **HARD** | **HARD** | min disclosure |
| Capital Scale-up | **HARD** | **HARD** | **HARD** | **HARD** | **HARD** |
| Prop Desk (P7) | **HARD** | **HARD** | **HARD** + portfolio | **HARD** | **HARD** |

## 4.3 Co-Design Clusters (must not be “fixed alone”)

| Cluster | Members | Split-fix failure mode |
|---|---|---|
| Truth Cluster | Fill Confirm · Fill Truth · Position Sync · Reconciliation · Startup Recovery · State Persistence | False green / ghost positions |
| Safety Cluster | Kill · Emergency Flatten · Live Safety Gate · Trading Safety Layer | Checklist theater; cannot stop |
| Risk Cluster | Equity · Daily Loss · Drawdown · Exposure · Stop Loss | Limits without enforceable halt/protect |
| Validation Cluster | Testnet · Shadow · Small Capital · Scaling gates | Premature real capital |

## 4.4 Corrected answers to common dependency questions

| Question | Frozen answer |
|---|---|
| Does Risk depend on Truth? | **YES (HARD)** |
| Does Safety depend on Truth? | **YES (HARD)** for Gate/Flatten effectiveness |
| Does Validation depend on Risk? | **YES (HARD)** for Small Capital Ready |
| Can Gate ship before Truth? | **NO** as a standalone Phase |
| Can Daily Loss ship without Kill/Flatten? | **NO** as a closed Risk capability |

---

# Chapter 5 — Production Hardening Roadmap v2

**Canonical detail:** [`../hardening/Production_Hardening_Roadmap_v2.md`](../hardening/Production_Hardening_Roadmap_v2.md)

## 5.1 Freeze Statement

```text
Production Hardening Roadmap v2 = FROZEN
```

Changes after Freeze require an explicit **Architecture Freeze Amendment** (new dated section + CTO approval note). No silent roadmap edits during Phase implementation.

## 5.2 Phase Sequence (FROZEN)

```text
0   Audit Baseline                         DONE
0.8 Production Architecture Freeze         THIS DOCUMENT
1   Execution Truth Plane                  NEXT (not started)
2   Safety Control Plane
3   Risk Control Plane
4   Operational Reliability Plane          (partial parallel with 3 allowed)
5   Research Trust Plane                   (partial parallel with 6; blocks scale-up)
6   Small Capital Validation Plane         → Personal Production Grade (≤180d)
7   Prop Desk Evolution                    181–365d
```

## 5.3 Horizon Map

| Horizon | Planes | Outcome |
|---|---|---|
| 30 Days | Phase 1 complete; Phase 2 substantially underway | Truth + minimum Safety on Testnet |
| 90 Days | Phase 2–4 | Testnet Ready; Risk forced; Ops MVP |
| 180 Days | Phase 5 min + Phase 6 | Personal Production Grade |
| 365 Days | Phase 7 | Small Prop Desk Grade |

---

# Chapter 6 — Production Readiness Checklist

## 6.1 Testnet Ready

- [ ] Truth: Sync Mandatory on restart; mismatch fail-closed  
- [ ] Truth: Fill confirmation + reconciliation reportable  
- [ ] Safety: Kill enters safe-state; blocks opens  
- [ ] Safety: Live Safety Gate rejects unready promotion  
- [ ] Ops: Alerts for sync failure / order failure / kill trigger  
- [ ] Evidence: Soak/Drill logs retained  

## 6.2 Small Capital Ready

- [ ] Testnet Ready = PASS  
- [ ] Risk: Equity + Daily Loss + Drawdown enforceable  
- [ ] Risk: Exposure limits enforceable  
- [ ] Safety: Emergency Flatten drill PASS  
- [ ] Risk: Stop / protective exit drill PASS  
- [ ] Written: max capital, daily loss, exit criteria, owner  
- [ ] Research: minimum assumption disclosure present  
- [ ] Gate evidence pack archived  

## 6.3 Personal Production Grade Ready

- [ ] Small Capital Ready = PASS  
- [ ] Observation window without unexplained Truth/Risk incidents  
- [ ] Ops: Health / Alert / Incident closed-loop usable  
- [ ] State persistence: safe-state survives restart  
- [ ] No AI/Workflow bypass of execution spine (tests + spot checks)  
- [ ] Tracker/Change Log consistent with behavior  
- [ ] Written Go decision for Personal Production Grade  

## 6.4 Small Prop Desk Ready

- [ ] Personal Production Grade Ready = PASS  
- [ ] Strategy isolation (per-strategy limits / stop)  
- [ ] Portfolio risk controls enforceable  
- [ ] Capital allocation quotas enforceable  
- [ ] Strategy onboard/offboard procedure documented  
- [ ] Still single account / single primary venue  

---

# Chapter 7 — Capital Scaling Roadmap

**Principle:** Capital is a **privilege earned by evidence**, not a configuration toggle.

| Tier | Capital | Minimum Preconditions | Allowed Activity | Forbidden |
|---|---|---|---|---|
| **T0** | 0 (Paper/Shadow/Testnet) | Baseline + ongoing drills | Full system soak | Real funds |
| **T1** | **≤ 200 USDT** | Small Capital Ready; Gate green; written owner; Kill armed; Daily Loss ≤ configured hard cap | First Live validation window | Scale-up; multi-strategy expansion |
| **T2** | **≤ 1,000 USDT** | T1 observation PASS; no open Sev-1 Truth/Risk incidents; Ops alerting stable; protective exits proven in Live or equivalent drill | Controlled small live | Ignoring Gate; raising leverage beyond thin limits |
| **T3** | **≤ 5,000 USDT** | Personal Production Grade Ready; Research Trust minimum for scale; drawdown/daily-loss postmortems clean | Steady personal production | Prop-desk multi-strategy without Phase 7 |
| **T4** | **10,000+ USDT** | T3 stable window; Research robustness gates PASS; explicit scale approval; portfolio/strategy isolation if multi-strategy | Scale only under Prop Desk rules when multi-strategy | Institution-style multi-venue expansion |

### Tier transition rules (FROZEN)

1. No tier skip without written waiver (CTO/Release Manager).  
2. Any Sev-1 Truth/Safety/Risk incident → auto-demote to block-open until RCA closed.  
3. Capital increase requires Gate re-run + Change Log entry.  
4. Research claims cannot alone justify T2→T4 without Ops+Risk evidence.

---

# Chapter 8 — Phase Definition (FROZEN)

## Phase 0 — Audit Baseline

| Field | Content |
|---|---|
| Goal | Immutable baseline + governance docs |
| Problems Solved | No tag/branch/tracker |
| Dependencies | None |
| Deliverables | Tag, branch, audit/hardening docs |
| Acceptance | DONE |

## Phase 0.8 — Production Architecture Freeze

| Field | Content |
|---|---|
| Goal | Freeze architecture, roadmap, dependencies, checklists |
| Problems Solved | Conflicting maturity/phase docs; P0-driven temptation |
| Dependencies | Phase 0 |
| Deliverables | This PAS + Conflict Review + Freeze Confirmation |
| Acceptance | Architecture = FROZEN; Ready-for-Phase-1 design gate = YES/NO answered |

## Phase 1 — Execution Truth Plane

| Field | Content |
|---|---|
| Goal | Trusted fills/positions/recovery |
| Problems Solved | Sync/Fill/Reconcile/Startup/State gaps |
| Dependencies | Phase 0.8 Freeze |
| Deliverables | Truth cluster contracts + tests + docs |
| Acceptance | Fail-closed on mismatch; restart drill PASS |

## Phase 2 — Safety Control Plane

| Field | Content |
|---|---|
| Goal | System can stop and refuse unsafe admission |
| Problems Solved | Kill · Flatten · Gate · Safety Layer |
| Dependencies | Phase 1 Truth |
| Deliverables | Safety cluster + Gate evidence |
| Acceptance | Kill blocks opens; Gate rejects unready Live |

## Phase 3 — Risk Control Plane

| Field | Content |
|---|---|
| Goal | Enforceable risk while Safety allows trading |
| Problems Solved | Equity · Daily Loss · DD · Exposure · Stops |
| Dependencies | Phase 1 + Phase 2 |
| Deliverables | Risk plane + linkage to Kill/Flatten |
| Acceptance | Limit breach cannot continue opening risk |

## Phase 4 — Operational Reliability Plane

| Field | Content |
|---|---|
| Goal | Detect/respond/review faults |
| Problems Solved | Monitoring · Alerting · Health · Dashboard · Incidents · Ops Status |
| Dependencies | Observes Phase 1–3; may partially parallel Phase 3 |
| Deliverables | Ops MVP coupled to block-open/alerts |
| Acceptance | Critical failures always alert; incident process works |

## Phase 5 — Research Trust Plane

| Field | Content |
|---|---|
| Goal | Honest research evidence for capital decisions |
| Problems Solved | Backtest reliability · WFA · Robustness · Monte Carlo · Pipeline |
| Dependencies | Not required for Truth/Safety; **required for scale-up** |
| Deliverables | Trusted backtest contract + disclosure rules |
| Acceptance | No silent Live-equivalence; scale checklist references gates |

## Phase 6 — Small Capital Validation Plane

| Field | Content |
|---|---|
| Goal | Prove Personal Production Grade with real small capital |
| Problems Solved | Testnet→Shadow→Small Capital→Scaling validation |
| Dependencies | Phase 1–4 HARD; Phase 5 minimum disclosure |
| Deliverables | Go/No-Go pack; capital tier evidence |
| Acceptance | Written Go for Personal Production Grade |

## Phase 7 — Prop Desk Evolution

| Field | Content |
|---|---|
| Goal | Small Prop Desk without Institution scope |
| Problems Solved | Portfolio risk · multi-strategy · allocation · isolation |
| Dependencies | Phase 6 Go |
| Deliverables | Desk controls + procedures |
| Acceptance | Small Prop Desk Ready checklist PASS |

---

# Chapter 9 — Non Goals (FROZEN)

SigForge Production Hardening **will not** build:

- Institution Grade Trading System  
- Multi Venue Trading  
- Multi Broker Trading  
- Multi Book Architecture  
- HFT Infrastructure  
- Market Making Infrastructure  
- Distributed Trading Cluster  
- Multi Team Collaboration Infrastructure  
- Large Fund Infrastructure  
- Institutional Compliance Infrastructure  

Any proposal that expands into Non Goals requires a **new product charter**, not a Hardening Phase amendment.

---

## Document Control

| Version | Date | Note |
|---|---|---|
| 1.0 | 2026-07-25 | Phase 0.8 Freeze — canonical Production Architecture Specification |

```text
Production Architecture = FROZEN
```
