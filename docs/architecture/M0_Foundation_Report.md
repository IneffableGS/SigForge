# M0 Foundation Report

> **Phase:** M0 Architecture Foundation  
> **Date:** 2026-07-18  
> **Result:** **COMPLETE** (documentation / freeze only)  
> **Business code modified:** **None**  
> **M1 started:** **No**  

---

## 1. Executive summary

M0 established an **Architecture Foundation** for SigForge Quant OS migration:

1. **Architecture Freeze** — Target planes, spine, and collaboration model locked.  
2. **Layer Mapping Freeze** — Engine ↔ `layer*` dual narrative frozen.  
3. **Dependency Analysis** — Import graph, SCC, plane-edge violations recorded.  
4. **Architecture Rules Check** — Four-plane, contract boundary, God Object, duplication, hidden execution paths reviewed.  
5. **Architecture Test Design** — Guard/spine/policy tests specified for M1+ (not implemented in M0).  
6. **Module Baseline Analysis** — LOC, ownership, debt modules inventoried.  

**Conclusion:** The codebase is a viable Quant OS starting point (TradeIntent, Hard Risk, Council, Bus, OMS/Adapters exist) but **does not yet satisfy** Target four-plane or Contract Spine purity. M1 may proceed under Implementation Plan constraints.

---

## 2. Deliverables checklist

| Deliverable | Path | Status |
|-------------|------|--------|
| Architecture Baseline | `docs/architecture/Architecture_Baseline.md` | Done |
| Dependency Baseline | `docs/architecture/Dependency_Baseline.md` | Done |
| Module Baseline | `docs/architecture/Module_Baseline.md` | Done |
| M0 Foundation Report | this file | Done |
| Migration board | `docs/architecture/migration-board.md` | Done |
| Target ADR freeze | `docs/adr/0201`–`0206` → Accepted | Done |
| Dep scan tooling | `scripts/_m0_dep_scan.py` | Done (analysis only) |

---

## 3. Workstream results

### 3.1 Architecture Freeze

- Frozen on `SigForge_Target_Architecture.md` + ADR-0201–0206 Accepted.  
- Control plane prohibitions restated (no Signal/Risk/Order bypass).  
- Collaboration model frozen: Contract + Event + Orchestrator.

### 3.2 Layer Mapping Freeze

- Full map in `Architecture_Baseline.md` §3 and `Module_Baseline.md`.  
- Explicit: **no** `layer0`–`layer7` deletion; **no** forced `engines/*` move in M0/M1.

### 3.3 Dependency Analysis

- Large SCC couples Control + Cognition + `layer5_execution` + Evolution.  
- Confirmed violation: `layer2_factor` → `layer5_execution.bridge.whitelist`.  
- CLI/application deep-reach into execution assembly.  
- Details: `Dependency_Baseline.md`.

### 3.4 Architecture Rules Check

| Check | Result | Severity for migration |
|-------|--------|------------------------|
| Violating four-plane dependencies | **Yes** | P0/P1 — break in M2/M3 |
| Violating Contract Boundary | **Yes** | P0 — M1 contracts |
| God Object | **Yes (factory/application)** | P1/P2 — incremental slim |
| Duplicate responsibilities | **Yes** | P0–P2 mapped in Gap |
| Hidden Order/Execution paths | **Yes (workflow bridge_paper; protector; bridge book)** | P0/P1 — M3 + ADR-0009 |

### 3.5 Architecture Test Design

- Spec only in `Architecture_Baseline.md` §5.  
- No product test suite changes required to close M0.  
- First implementation wave: M1 `arch_spine_contracts_exist` + allowlisted import guards.

### 3.6 Module Baseline Analysis

- Size leaders: `layer1_data`, `application`, `cli`, `layer2_forecast`, `layer4_decision`.  
- God assembly: `application/factory.py` (~927 lines).  
- Policy+Execution collocation in `layer5_execution` confirmed.

---

## 4. Findings detail (required checks)

### 4.1 Four-plane dependency violations

1. **Cognition → Execution/Policy package:** `layer2_factor/engine.py` imports bridge whitelist.  
2. **Control → Execution internals:** `cli`/`application` import `SignalBridge`, `BinanceExchange`, OMS-adjacent types.  
3. **Cyclic SCC** prevents clean plane layering until event/contract seams exist.

### 4.2 Contract Boundary violations

1. Missing spine types: `OrderCommand`, `PolicyVerdict`, `AlphaAssessment`, `SignalBundle`, `Prediction`, multi-quality `Outcome`.  
2. OMS consumes `TradeIntent` directly.  
3. Layer-local schemas (`Forecast`, `Research`) act as de-facto contracts without `contracts/` ownership.

### 4.3 God Objects

1. `application/factory.py` — multi-plane composition root.  
2. `application` + `cli` packages — broad fan-out.  
3. `layer5_execution` — Policy + OMS + Adapter god-package.

### 4.4 Duplicate responsibilities

Risk (soft/hard/gates), Portfolio (agent vs sizing), Alpha (gates vs assessment), Signal (store vs bridge), Replay (three meanings), Plugin registries (five+).

### 4.5 Hidden Order / Execution paths

1. **`workflow/nodes/bridge_paper.py`** — paper/shadow execution without full `ExecutionPipeline` / `RiskEngine`.  
2. **`protector.py`** — direct `create_entry_order` for protective exits.  
3. **`SignalBridge`** — parallel intent/fill store vs OMS truth (ADR-0206 debt).  
4. **No** L4 direct broker order API found (AI red line currently holds at import level).

---

## 5. Explicit prohibitions honored

| Prohibition | Honored? |
|-------------|----------|
| Modify trading logic | Yes |
| Delete layer0–layer7 | Yes |
| Large refactor | Yes |
| Implement M1 Contract Layer | Yes (not started) |
| Modify business Python packages for features | Yes |

Only documentation + ADR status + optional analysis script under `scripts/`.

---

## 6. M0 Exit criteria (from Migration / Implementation Plan)

| Criterion | Status |
|-----------|--------|
| ADR-0201, 0202, 0205, 0206 Accepted | **Met** (0203/0204 also Accepted for freeze consistency) |
| Frozen layer↔Engine map | **Met** |
| Gap P0 attached to M1/M3 on board | **Met** |
| Written ban on multi-core big-bang / engines move | **Met** (`Architecture_Baseline` §1/§6) |
| Runtime Citizens naming conflict noted | **Met** (board + baselines reference Governance vs Migration) |

**M0 Exit: PASS → M1 may start when scheduled.**

---

## 7. Recommended first M1 actions (do not execute in M0)

1. WP-M1.1 spine contract types + `tests/test_contracts_spine.py`  
2. Import allowlist test for `layer2_factor`→`layer5` debt  
3. Decision Ledger v0 (persistence only)  

---

## 8. Sign-off

| Role | Item |
|------|------|
| Agent | Baselines and report generated from AST/code inspection 2026-07-18 |
| Human | Review baselines; authorize M1 kickoff separately |

**M0 Foundation is complete.**
