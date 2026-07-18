# Dependency Baseline（M0）

> **Phase:** M0 Architecture Foundation  
> **Date:** 2026-07-18  
> **Method:** AST import scan `scripts/_m0_dep_scan.py` over `src/sigforge/**/*.py`  
> **Scope:** Top-level package edges only (not every submodule)  

---

## 1. Dependency Analysis Summary

| Metric | Value |
|--------|-------|
| Top-level packages with outbound edges | 19 |
| Largest SCC (Tarjan) | **16 packages** in one cycle cluster |
| Approximate LOC by top package | `layer1_data` 6537; `application` 5667; `cli` 4975; … |
| Cognition → `layer5_execution` edges | **Yes** (`layer2_factor`) |
| CLI → `layer5_execution` | **Yes** |
| `create_entry_order` outside `exchange/` | `oms.py`, `protector.py` (expected for OMS/protector) |

---

## 2. Top-level adjacency (import edges)

Format: `source → [destinations]` with plane tag.

| Source | Plane (assigned) | Imports |
|--------|------------------|---------|
| `api` | Control | application, core, layer0_universe, layer1_data, layer2_factor, layer4_decision, layer5_execution, layer7_evolution, notifications, ui |
| `application` | Control | cli, contracts, core, intelligence, layer0–7 (many), notifications, persistence |
| `cli` | Control | api, application, core, intelligence, layers, notifications, tui, workflow, **layer5_execution** |
| `workflow` | Control | application, **layer5_execution**, layer7_evolution |
| `layer0_universe` | Cognition | application, core |
| `layer1_data` | Cognition | core, layer2_forecast |
| `layer2_forecast` | Cognition | application, core, intelligence, layer1_data, layer2_graph, layer4_decision |
| `layer2_factor` | Cognition | application, core, layer1_data, layer2_forecast, layer2_graph, **layer5_execution** |
| `layer3_research` | Cognition | core, intelligence, layer1_data, layer2_factor, layer4_decision, layer6_memory |
| `layer3_scenario` | Cognition | core, intelligence, layer1_data |
| `layer4_decision` | Cognition | contracts, core, intelligence, layer1_data, layer2_forecast, layer3_*, layer6_memory, layer7_evolution |
| `intelligence` | Cognition | core, layer1_data, layer2_forecast, layer4_decision |
| `layer6_memory` | Cognition | core |
| `layer5_execution` | Execution+Policy (mixed) | application, audit, contracts, core, layer2_factor, layer7_evolution, persistence |
| `layer7_evolution` | Evolution | application, core, layer1_data, layer2_*, layer5_execution, layer6_memory, persistence |
| `contracts` | Cross-cutting | *(no outbound tops in scan)* |
| `core` | Cross-cutting | *(mostly std/third; not listed as sigforge tops)* |
| `persistence` | Cross-cutting | contracts, core |
| `audit` | Cross-cutting | contracts |
| `notifications` | Control | core, layer4_decision |
| `tui` | Control | application |

---

## 3. Cycles

**Strongly connected component (packages):**

`api, application, cli, intelligence, layer0_universe, layer1_data, layer2_factor, layer2_forecast, layer3_research, layer3_scenario, layer4_decision, layer5_execution, layer7_evolution, notifications, tui, workflow`

**Interpretation:** Control, Cognition, mixed Execution/Policy, and Evolution are **not** acyclic today. Lazy imports reduce runtime blow-ups but **do not** clear architectural cycles.

**Migration implication:** M2/M3 must break edges via Contracts/Events; do not “fix” by big moves in M0/M1.

---

## 4. Four-plane violation checklist

| Check | Result | Evidence |
|-------|--------|----------|
| Cognition ↛ Execution/Policy internals | **VIOLATION** | `layer2_factor/engine.py` imports `layer5_execution.bridge.whitelist` |
| Control ↛ create Order / own execution internals | **VIOLATION (soft)** | `cli` → `layer5_execution` (paper/admin/bridge); `application/factory.py` constructs `BinanceExchange` / `SignalBridge` |
| Research/Prediction ↛ Broker order API | **PASS (direct)** | No `create_entry_order` in layer2/3/4 |
| AI ↛ Broker | **PASS (direct)** | No exchange order API in `layer4_decision` / `intelligence` |
| Cross-plane via EventBus only | **FAIL** | Dominant pattern is sync imports through `application` |

---

## 5. Contract Boundary violations

| Expected contract | In `contracts/` today? | Boundary issue |
|-------------------|------------------------|----------------|
| TradeIntent | Yes | OK |
| OrderCommand | **No** | Pipeline/OMS use `TradeIntent` directly |
| PolicyVerdict | **No** | Only `RiskCheckResult` |
| AlphaAssessment / SignalBundle / Prediction / ResearchEvidence | **No** (near-types in layers) | Cognition types leak across layers without spine |
| Outcome (multi-quality) | **No** (partial `TradeOutcome` in L7) | Evolution not on spine contract |

**Contract Boundary rule (Target):** engines exchange only contracts/events.  
**Baseline:** **not met** — modules depend on concrete layer packages and incomplete contracts.

---

## 6. Hidden / alternate Order–Execution paths

| Path | Entry | Bypasses? | Notes |
|------|-------|-----------|-------|
| Main trade | `TradeService` → handler → `ExecutionPipeline` → Risk/Approval → OMS/Bridge | Policy present | Canonical |
| Analyze publish without handler | Council may publish `TRADE_INTENT` with `with_execution=False` | No execution subscriber | Safe-ish |
| **Workflow `bridge_paper`** | `workflow/nodes/bridge_paper.py` → `execute_paper_intent` / SignalBridge | **Skips full ExecutionPipeline/RiskEngine** | Documented experimental; live forbidden in node |
| **Protector** | `protector.py` → `exchange.create_entry_order` | Protective exit path | Must remain Policy-governed in M3 review |
| Freqtrade process | External strategy reads Bridge | Adapter | Second book risk (OMS truth) |
| Admin fill-ingest | CLI → Bridge fills → ledger | Ops | Not alpha path |

No evidence of `layer4_decision` calling `create_entry_order` directly (good for ADR-0002/0205).

---

## 7. Reproducibility

```text
python scripts/_m0_dep_scan.py
```

Re-run at each Migration Exit; attach delta in phase report.

---

## 8. Debt to track (not fixed in M0)

1. Break `layer2_factor` → `layer5_execution` (whitelist belongs outside Prediction).  
2. Narrow CLI/application imports of execution internals behind Control ports.  
3. Eliminate SCC via contract/event seams (M2+).  
4. Elevate Bridge fills into OMS truth (M3).  
5. Workflow parity or hard isolation from production sizing/risk (ADR-0009).  
