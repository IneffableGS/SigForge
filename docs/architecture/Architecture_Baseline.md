# Architecture Baseline（M0 Freeze）

> **Phase:** M0 Architecture Foundation  
> **Date:** 2026-07-18  
> **Status:** Frozen for Migration M1 entry  
> **Code changes:** None (documentation freeze only)  
> **Authority:** Accepted ADR-0201–0206 + Target Architecture + this baseline  

---

## 1. Architecture Freeze Statement

As of this document, SigForge’s **target architecture** for migration is frozen as:

**AI Native Quantitative Trading Operating System**  
organized as **Control + Four Planes + Cross-cutting**, with the **Contract Spine** and **Contract + Event + Orchestrator** collaboration model.

| Artifact | Path | Freeze role |
|----------|------|-------------|
| Target Architecture | `docs/architecture/SigForge_Target_Architecture.md` | Target semantics |
| Migration Plan | `docs/architecture/SigForge_Migration_Plan.md` | Phase gates |
| Implementation Plan | `docs/architecture/SigForge_Implementation_Plan.md` | Work packages |
| Gap Analysis | `docs/architecture/SigForge_Gap_Analysis.md` | P0/P1/P2 backlog |
| Target ADRs | `docs/adr/0201`–`0206` | **Accepted** (M0) |
| Bootstrap ADRs | `docs/adr/0001`–`0012` | Still highest for identity/red lines |
| Layer map | §3 below + `Dependency_Baseline.md` | Dual narrative freeze |

**Explicit non-goals of M0 (confirmed):**

- No business/trading logic changes  
- No deletion of `layer0`–`layer7`  
- No large refactor / `engines/*` physical move  
- No M1 Contract Layer implementation  

---

## 2. Frozen Target Shape

### 2.1 Planes

| Plane | Role | Must not |
|-------|------|----------|
| **Control** | Entry + orchestration (CLI/API/Orchestrator) | Generate Signal; mutate Risk; create Order/OrderCommand; bypass Policy |
| **Cognition** | Data, Research, Prediction, Alpha, Signal, AI | Call Broker; own OMS truth |
| **Policy** | Risk, Portfolio, Approval | Talk to Exchange directly |
| **Execution** | OMS + Adapters | Predict markets; second ledger of truth |
| **Evolution** | Optimization, AI Evolution | Place orders |
| **Cross-cutting** | Contracts, Bus, Persistence, Plugin Host | Own alpha decisions |

### 2.2 Contract Spine (frozen)

```
MarketSnapshot → ResearchEvidence → Prediction → AlphaAssessment
  → SignalBundle → TradeIntent → PolicyVerdict → OrderCommand
  → Order/Fill/Position → Outcome → EvolutionUpdate
```

Policy order (frozen):

```
TradeIntent → Risk Pre-check → Portfolio Sizing → Risk Post-check
  → Approval → OrderCommand
```

### 2.3 Collaboration (frozen)

**Contract + Event + Orchestrator** — not pure sync cross-plane, not Event Swarm.

---

## 3. Layer Mapping Freeze

Logical Engine ↔ current package (dual narrative; **no rename in M0**):

| Target Engine | Plane | Current primary packages |
|---------------|-------|---------------------------|
| Control / Orchestrator | Control | `cli/`, `api/`, `application/`, `tui/`, `ui/` |
| Data | Cognition | `layer0_universe/`, `layer1_data/` |
| Research | Cognition | `layer3_research/`, `layer3_scenario/` |
| Prediction | Cognition | `layer2_forecast/`, `layer2_factor/`, `layer2_graph/` |
| Alpha (Assessment) | Cognition | fragments in `layer7_evolution/alpha/` (**not first-class**) |
| Signal | Cognition | `persistence/signal_store.py`, bridge rows (**not first-class**) |
| AI | Cognition | `layer4_decision/`, `intelligence/`, `layer6_memory/` |
| Risk | Policy | `layer5_execution/risk/` |
| Portfolio | Policy | **missing** (soft: `PortfolioManagerAgent`) |
| Approval | Policy | `layer5_execution/approval.py` |
| OMS | Execution | `layer5_execution/oms.py` |
| Execution Adapter | Execution | `layer5_execution/exchange/`, `bridge/` |
| Evolution / Optimization | Evolution | `layer7_evolution/` |
| Contracts / Bus / Persistence | Cross-cutting | `contracts/`, `core/`, `persistence/` |
| Workflow (bypass) | Control (experimental) | `workflow/` |

**Freeze rule:** Mapping may be refined in docs only until M3; physical moves deferred.

---

## 4. Architecture Rules Check (design-time)

Rules checked against Target + ADR-0201/0202/0205/0206. Evidence detail: `Dependency_Baseline.md`, `M0_Foundation_Report.md`.

| Rule | Baseline result |
|------|-----------------|
| Four-plane dependency discipline | **FAIL (current)** — cycles; Cognition→`layer5_execution`; CLI→execution internals |
| Contract Boundary | **FAIL (current)** — spine types mostly missing; only `TradeIntent`/`OrderResult`/`Position` |
| No God Object | **WARN** — `application/factory.py` ~900+ LOC assembly hub |
| No duplicate responsibilities | **WARN** — Risk soft/hard; Portfolio soft/sizing; multiple “replay” meanings |
| No hidden Order/Execution paths | **WARN** — `workflow` `bridge_paper`; Protector direct `create_entry_order`; Bridge second book |

M0 **records** these as migration drivers; **does not fix** them in code.

---

## 5. Architecture Test Design (for M1+)

Tests are **specified here**, not implemented in M0 (no product test code changes required for freeze). Prefer adding under `tests/architecture/` starting M1.

### 5.1 Import / plane guard tests (M1+)

| Test ID | Intent |
|---------|--------|
| `arch_no_cognition_import_layer5_execution` | Fail if `layer2_*`/`layer3_*`/`layer4_*` import `layer5_execution` (allowlist temporary for known debt: `layer2_factor` whitelist) |
| `arch_cli_does_not_call_exchange_client` | CLI modules must not import `BinanceExchange` / `create_entry_order` |
| `arch_no_ai_to_broker` | `layer4_decision` / `intelligence` must not import exchange order APIs |

### 5.2 Contract presence tests (M1)

| Test ID | Intent |
|---------|--------|
| `arch_spine_contracts_exist` | `OrderCommand`, `PolicyVerdict`, `AlphaAssessment`, `SignalBundle`, `Prediction`, `Outcome` importable |
| `arch_prediction_not_order_action` | Prediction model has no BUY/SELL order enum |

### 5.3 Policy / execution path tests (M3)

| Test ID | Intent |
|---------|--------|
| `arch_policy_sequence_paper` | Ledger/events show Pre→Size→Post→Approval→OrderCommand |
| `arch_bridge_success_not_filled` | Adapter enqueue ≠ OMS Filled |
| `arch_workflow_bridge_paper_no_live` | `bridge_paper` rejects live |

### 5.4 Plugin / event tests (M2/M4)

| Test ID | Intent |
|---------|--------|
| `arch_command_not_in_ledger_facts` | Commands are not ledger facts |
| `arch_plugin_tier3_no_trading_decision` | Tier3 cannot approve/risk-override |

### 5.5 Baseline measurement (M0 done)

| Metric | Method | Baseline value |
|--------|--------|----------------|
| Top-level import edges | `scripts/_m0_dep_scan.py` | See Dependency_Baseline |
| Strongly connected component size | same | 1 large SCC (Control+Cognition+Execution+Evolution) |
| Contracts LOC | package line count | ~129 LOC in `contracts/` |

Re-run scan after each Migration phase Exit to show debt reduction.

---

## 6. Entry criteria for M1

M1 may start only when:

1. This baseline + Dependency/Module baselines + M0 report exist  
2. ADR-0201, 0202, 0205, 0206 are Accepted  
3. Team acknowledges: no multi-core big-bang; no layer deletion  

---

## 7. Related baselines

- `docs/architecture/Dependency_Baseline.md`  
- `docs/architecture/Module_Baseline.md`  
- `docs/architecture/M0_Foundation_Report.md`  
- `docs/architecture/migration-board.md`  
