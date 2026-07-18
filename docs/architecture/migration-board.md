# SigForge Migration Board

> **Updated:** 2026-07-18 (M3 WP0 — Engine Boundary board + design/plan alignment)  
> **Phases:** M0–M5 per `SigForge_Migration_Plan.md` / `SigForge_Implementation_Plan.md`  
> **M3 plan:** [`docs/implementation/M3_Engine_Boundary_Implementation_Plan.md`](../implementation/M3_Engine_Boundary_Implementation_Plan.md)  
> **M3 design:** [`docs/architecture/M3_Engine_Boundary_Design.md`](M3_Engine_Boundary_Design.md)

## Phase status

| Phase | Name | Status |
|-------|------|--------|
| M0 | Architecture Foundation | **DONE** |
| M1 | Contract Layer | **DONE** (WP0–WP7; see Exit checklist — **not** Policy full seq / Quant OS runtime loop) |
| M2 | Event Backbone | **DONE** (WP0–WP10; see Exit checklist — **not** ReplayEngine / Aggregate Runtime / Policy full seq) |
| M3 | Engine Boundary | **IN PROGRESS** (M2 DONE; blocked cleared; WP0 docs) |
| M4 | Plugin Host | BLOCKED on M3 |
| M5 | AI Evolution | BLOCKED on M4 |

## Naming

| Label | Meaning |
|-------|---------|
| Governance Phase 0 | Historical ADR bootstrap — completed earlier |
| Runtime Citizens Phase 1 | `Phase1_Runtime_Citizens_Plan.md` (ADR-0101–0106) — coordinates with Migration M1/M3 |
| Migration M0–M5 | Quant OS target migration |

## Gap → Phase

| Gap ID | Title | Phase | Status |
|--------|-------|-------|--------|
| P0-01 | OrderCommand | M1 | **Contract landed (M1)** — `OrderCommand` + `order_command_factory`; flag path `use_order_command=false` default; live force-off; OMS still default `execute_intent` |
| P0-02 | Policy sequence | M3 (types M1) | Open — Pre→Portfolio→Post **not** landed; M1 only `PolicyVerdictPartial` from real Risk/Approval |
| P0-03 | Portfolio engine | M3 | Open |
| P0-04 | OMS sole truth | M3 | Open |
| P0-05 | PolicyVerdict | M1 + M3 | **Partial (M1)** — `PolicyVerdictPartial` + adapters + invariant tests; full `PolicyVerdict` / sequence → M3 |
| P0-06 | AI boundary hardening | M1 types + M5 runtime | Partial — spine types + Builder; L0–L3 runtime → M5 |
| P0-07 | Outcome multi-quality | M1 | **Contract landed (M1)** — `Outcome` contract + `to_outcome` + min-write tests; L7 `TradeOutcome` bridge retained |
| P0-08 | Decision Ledger | M1 v0 + M2 projector | **Partial+** — M1 v0 + M2 `DecisionLedgerProjector` (intent/outcome/prediction; flag `ledger_projector_v1=false` default); full Research→Outcome chain still incremental |
| P1-01 | AlphaAssessment | M1 + M5 | **Partial (M1)** — type in `contracts/alpha.py`; **unwired** on main path (debt) |
| P1-02 | SignalBundle | M1 + M5 | **Partial (M1)** — type in `contracts/signal.py`; **unwired** on main path (debt) |
| P1-03 | Prediction | M1 + M2 | **Partial** — M1 adapter + M2 `prediction_published` EventType / optional projection |
| P1-04 | ResearchEvidence | M1 | **Contract landed (M1)** — `ResearchEvidence` + `research_to_evidence` adapter |
| P1-05/06/10 | Events / Command / projection | M2 | **Landed (M2 v0)** — spine EventTypes + Envelope; CommandBus; Ledger projector; flags default off |
| P1-07/11/12 | Risk split / TradingState / OMS-Exec | M3 | Open |
| P1-08 | Plugin Host | M4 | Open |
| P1-09 | Agent Runtime | M5 | Open |
| P2-01 | Schema Registry | M2 | **Landed (v0)** — `SchemaRegistry` type+version; strict bus flag default off |
| P2-* (rest) | DLQ/Replay/Fusion/… | M4 / M5 | Open — ReplayEngine **explicitly M5**; DLQ not claimed |

## M0 findings (debt drivers)

| ID | Finding | Owner phase |
|----|---------|-------------|
| D-M0-01 | SCC across Control/Cognition/Execution/Evolution | M2–M3 |
| D-M0-02 | `layer2_factor` → `layer5_execution` | M3 |
| D-M0-03 | Missing spine contracts | M1 — **core slice landed** (Prediction/Policy partial/OrderCommand/Outcome/Ledger v0); Alpha/Signal types only |
| D-M0-04 | `factory.py` god assembly | M2–M5 incremental |
| D-M0-05 | `workflow/bridge_paper` bypasses full pipeline | M3 + ADR-0009 |
| D-M0-06 | SignalBridge second book | M3 |

## ADR freeze (Target)

| ADR | Title | Status |
|-----|-------|--------|
| 0201 | Four Plane Architecture | Accepted (M0) |
| 0202 | Contract Spine Design | Accepted (M0) |
| 0203 | Event Driven Architecture | Accepted (M0) |
| 0204 | Plugin Host Architecture | Accepted (M0) |
| 0205 | AI Permission Boundary | Accepted (M0) |
| 0206 | OMS / Execution Separation | Accepted (M0) |

---

## M1 Exit checklist

Per `docs/implementation/M1_Contract_Implementation_Plan.md` §5. Reflects `feat/m1-contracts` through WP6 + WP7 docs.

| # | Criterion | Status |
|---|-----------|--------|
| 1 | Review constraints R-P1-1…R-P1-3 locked by tests | **Done** — `test_policy_partial_invariants.py`, spine/adapters |
| 2 | Five focus contracts + supporting types in `contracts/` | **Done** — Prediction, Policy partial, OrderCommand, Outcome, Ledger refs + cognition types |
| 3 | Adapters: Prediction downgrade + Partial invariants | **Done** — WP2 |
| 4 | TradeIntentBuilder + IntentSource; Supervisor delegates | **Done** — WP3 |
| 5 | Ledger v0 queryable; scope documented | **Done** — WP4; decision–execution min projection only |
| 6 | OrderCommand flag default false; paper testable; no empty-stub allow | **Done** — WP5 |
| 7 | Outcome min-write obligation tested | **Done** — WP6 |
| 8 | `analyze` / `trade --paper` default path no obvious regression | **Done** — default flag off; regression suite unchanged at WP6 |
| 9 | No layer deletion; no new AI→Broker edge | **Done** |
| 10 | Gap / migration-board updated | **Done** — WP7 |
| 11 | **Not claimed:** Policy full Pre→Size→Post; Quant OS runtime closed loop; Alpha/Signal on main path | **Explicit** — remains M3/M5 debt |

**M1 test slice (2026-07-18):** 33 passed — `test_contracts_spine`, `test_contract_adapters`, `test_policy_partial_invariants`, `test_intent_builder`, `test_order_command_path`, `test_decision_ledger`, `test_outcome_contract`.

---

## M2 Exit checklist

Per `docs/implementation/M2_Event_Implementation_Plan.md` WP10 + design §11. Reflects `feat/m2-event-*` through WP0–WP10.

| # | Criterion | Status |
|---|-----------|--------|
| 1 | Spine EventTypes enumerable; legacy `trade_intent`/`outcome` retained | **Done** — WP1; `test_event_catalog_spine.py` |
| 2 | EventEnvelope + legacy mapping (`trace_id`↔correlation, `source`↔producer) | **Done** — WP2; `test_event_envelope.py` |
| 3 | EventStore sequence / correlation alias / Envelope append+read | **Done** — WP3; `test_event_store_envelope.py` |
| 4 | Schema Registry v0 register/get/validate/list_versions | **Done** — WP4; `test_schema_registry.py` |
| 5 | EventBus Validate→Store→handlers; compat dual-track; strict default off | **Done** — WP5; `test_event_bus.py` + `test_event_bus_compat.py` |
| 6 | CommandEnvelope + CommandBus; Command ≠ EventStore/Ledger facts; idempotency | **Done** — WP6; `test_command_bus.py` + `test_command_event_separation.py` |
| 7 | AggregateTransitionCatalog contract only (no Runtime) | **Done** — WP7; `test_aggregate_transitions.py` |
| 8 | DecisionLedgerProjector + event_id / stage idempotency | **Done** — WP8; `test_ledger_projector.py` |
| 9 | Feature flags default false; thin dual-publish; projector wiring; no Policy-skip order path | **Done** — WP9; `test_spine_events_emitted.py` |
| 10 | Gap / migration-board updated; Replay **not** claimed | **Done** — WP10 |
| 11 | **Not claimed:** ReplayEngine (M5); full Aggregate/ES Runtime; Policy Pre→Portfolio→Post (M3); full DLQ / distributed bus | **Explicit** |

**M2 acceptance suite (2026-07-18):** 58 passed — catalog, envelope, store, registry, command(+separation), aggregate, ledger projector, event_bus(+compat), spine emit.
