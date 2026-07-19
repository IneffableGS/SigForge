# SigForge Migration Board

> **Updated:** 2026-07-19 (G01-B-Ledger v0 PASS — Production Event Golden; **≠ FullStore / ≠ live ready**)  
> **Phases:** M0–M5 per `SigForge_Migration_Plan.md` / `SigForge_Implementation_Plan.md`  
> **M3 plan:** [`docs/implementation/M3_Engine_Boundary_Implementation_Plan.md`](../implementation/M3_Engine_Boundary_Implementation_Plan.md)  
> **M3 design:** [`docs/architecture/M3_Engine_Boundary_Design.md`](M3_Engine_Boundary_Design.md)  
> **M4 design:** [`docs/architecture/M4_Plugin_Host_Design.md`](M4_Plugin_Host_Design.md)  
> **M4 plan:** [`docs/implementation/M4_Plugin_Host_Implementation_Plan.md`](../implementation/M4_Plugin_Host_Implementation_Plan.md)  
> **M5 design:** [`docs/architecture/M5_AI_Runtime_Design.md`](M5_AI_Runtime_Design.md)  
> **M5 plan:** [`docs/implementation/M5_AI_Runtime_Implementation_Plan.md`](../implementation/M5_AI_Runtime_Implementation_Plan.md)

## Phase status

| Phase | Name | Status |
|-------|------|--------|
| M0 | Architecture Foundation | **DONE** |
| M1 | Contract Layer | **DONE** (WP0–WP7; see Exit checklist — **not** Policy full seq / Quant OS runtime loop) |
| M2 | Event Backbone | **DONE** (WP0–WP10; see Exit checklist — **not** Aggregate Runtime / Policy full seq; ReplayEngine delivered in M5) |
| M3 | Engine Boundary | **DONE** (S1–S5; flags default off; paper spine available — see Exit checklist) |
| M4 | Plugin Host | **DONE** (WP0–WP4.5 + Exit; flag default off; see Exit checklist — **not** Marketplace / usage metrics / Data·Tools cutover / M5 Agent Runtime) |
| M5 | AI Evolution | **DONE** (WP0–WP-M5.9 + Exit; flags default off; see Exit checklist — **not** M6 / marketplace / Simulation / engines/* move) |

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
| P0-02 | Policy sequence | M3 (types M1) | **Closed** — paper + `policy_spine_v1` Pre→Size→Post→Approval→Verdict→OrderCommand (flag default off; live force-off) |
| P0-03 | Portfolio engine | M3 | **Closed** — PortfolioEngine v0 hard sizing (`equity_pct_v0`); PM Agent remains soft advisor |
| P0-04 | OMS sole truth | M3 | **Closed** — paper path + `oms_truth_strict`; adapter accept ≠ Filled; **note:** live `fill_ingest` Position residual remains |
| P0-05 | PolicyVerdict | M1 + M3 | **Closed for wiring** — full `PolicyVerdict` object on spine (flag path); Partial adapters retained |
| P0-06 | AI boundary hardening | M1 types + M5 runtime | **Closed (M5 v0)** — L0–L3 Gate/Builder/Supervisor under flag; default off = M1 ignore rollback |
| P0-07 | Outcome multi-quality | M1 | **Contract landed (M1)** — `Outcome` contract + `to_outcome` + min-write tests; L7 `TradeOutcome` bridge retained |
| P0-08 | Decision Ledger | M1 v0 + M2 projector | **Partial+** — M1 v0 + M2 `DecisionLedgerProjector` (intent/outcome/prediction; flag `ledger_projector_v1=false` default); full Research→Outcome chain still incremental |
| P1-01 | AlphaAssessment | M1 + M5 | **Partial (M1)** — type in `contracts/alpha.py`; **unwired** on main path (debt) |
| P1-02 | SignalBundle | M1 + M5 | **Partial (M1)** — type in `contracts/signal.py`; **unwired** on main path (debt) |
| P1-03 | Prediction | M1 + M2 | **Partial** — M1 adapter + M2 `prediction_published` EventType / optional projection |
| P1-04 | ResearchEvidence | M1 | **Contract landed (M1)** — `ResearchEvidence` + `research_to_evidence` adapter |
| P1-05/06/10 | Events / Command / projection | M2 | **Landed (M2 v0)** — spine EventTypes + Envelope; CommandBus; Ledger projector; flags default off |
| P1-07 | Risk split + explainability | M3 | **Closed** — Exposure/Rules/Decision behind flag; stable `rule_id` / reason codes |
| P1-11 | TradingState | M3 | **Closed** — NORMAL/REDUCING/HALTED behind flag |
| P1-12 | OMS/Execution boundary | M3 | **Closed** — tests + `engine-boundary-map.md`; logical boundary (no `engines/*` move) |
| P1-08 | Plugin Host | M4 | **Closed (M4 v0)** — Host/SDK/Resolver/Tier + Research·Forecast via Host (flag); Catalog placeholder; flag default off; Marketplace / Data·Tools cutover deferred |
| P1-09 | Agent Runtime | M5 | **Closed (M5 v0)** — Runtime SM/timeout/cost/trace + ToolGateway; flag default off |
| P2-01 | Schema Registry | M2 | **Landed (v0)** — `SchemaRegistry` type+version; strict bus flag default off |
| P2-09 | Compatibility / Tier / Catalog | M4 | **Closed (M4 v0)** — Compatibility + SandboxTier + Catalog placeholder; usage metrics **not** implemented |
| P2-10 | Dependency Resolver | M4 | **Closed (M4 v0)** — topo + cycle detect on `activate_many` |
| P2-03 | Replay Engine | M5 | **Closed (M5 v0)** — Decision Flow ReplayEngine + `decision-replay` CLI; ≠ OHLCV backtest |
| P2-11 | Agent Evaluation | M5 | **Closed (M5 v0)** — EvaluationRecord → Evolution input + Gate; flag default off |
| P2-* (rest) | DLQ/Fusion/… | M4 / M5 | Open — DLQ/Fusion not claimed |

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

---

## M3 Exit checklist

Per `docs/implementation/M3_Engine_Boundary_Implementation_Plan.md` WP-EXIT + design §8. Reflects `feat/m3-engine-boundary` through S1–S5 + Exit docs.

| # | Criterion | Status |
|---|-----------|--------|
| 1 | paper + `policy_spine_v1`：完整 Policy 序可见 | **Done** — S2; `test_policy_sequence.py` |
| 2 | PortfolioEngine 边界 / hard sizing | **Done** — S1; `test_portfolio_engine.py` |
| 3 | Hard Reject 不可覆盖；reject → 无 OrderCommand | **Done** — S2 |
| 4 | Risk explainability：稳定 `rule_id` / reason codes | **Done** — S3; `test_risk_explainability.py` |
| 5 | Adapter 成功 ≠ Filled；OMS sole truth | **Done** — S5; `test_oms_truth_source.py` |
| 6 | Execution 无独立 Position 真相 API | **Done** — S5 + boundary-map |
| 7 | TradingState 三态行为 | **Done** — S4; `test_trading_state.py` |
| 8 | Flags default off；paper spine available；live force-off spine/command | **Done** |
| 9 | Gap / migration-board updated | **Done** — WP-EXIT |
| 10 | **Not claimed:** ReplayEngine (M5); Plugin Host (M4); Agent Runtime / L0–L3 (M5); physical `engines/*`; Alpha main path; live default `policy_spine_v1` | **Explicit** |

**M3 acceptance suite (2026-07-18):** 42 passed — portfolio, policy_sequence, risk_explainability, trading_state, oms_truth_source, policy_partial_invariants, order_command_path, spine_events_emitted, command_event_separation.

---

## M4 Exit checklist

Per `docs/implementation/M4_Plugin_Host_Implementation_Plan.md` WP-EXIT + design §11. Reflects `feat/m4-plugin-host` through WP0–WP4.5 + WP-EXIT. **Phase M4 = DONE** (acceptance: **30 passed**).

| # | Criterion | Status |
|---|-----------|--------|
| 1 | Host `list()` 含 plugin_id / version / binds_engine / permissions(granted) / tier / state | **Done** — `PluginHost.list()` + `test_register_activate_list` |
| 2 | Research + Forecast 在 flag=1 经 Host 激活 | **Done** — WP-M4.4 + `test_plugin_host_research_forecast` |
| 3 | 环依赖拒绝；劣质 Manifest 拒绝；永久禁止权拒绝 | **Done** — WP-M4.1/3 tests |
| 4 | activation + invoke 鉴权；Execution Adapter 非 `execution_engine` 拒绝 | **Done** — `test_plugin_permissions` |
| 5 | 无 Plugin→Broker / Hard override / Approval 放行 / OMS 真相写（静态审查 + 单测） | **Done** — forever-denied + Host gates |
| 6 | flag=1：旧门面无独立状态；无双写/双读/双激活；无第三路径 | **Done** — facade store / hybrid conflict tests |
| 7 | flag=0：`SIGFORGE_PLUGIN_HOST=0` 旧路径装载 Research+Forecast 通过 | **Done** — `test_flag_off_uses_legacy_path` |
| 8 | 未改 M1/M2/M3 设计边界；未实现 M5 能力 | **Done** — discipline (docs-only Exit) |
| 9 | Gap P1-08、P2-09/10(v0) 更新；migration-board M4 = **DONE** | **Done** — WP-EXIT |
| 10 | paper 冒烟：`pytest tests/test_research_plugin_registry.py` + Host 套件全绿 | **Done** — **30 passed** (WP-EXIT 2026-07-18) |
| 11 | **Not claimed:** Marketplace UI; usage/ops metrics; Data/Tools authority cutover; M5 Agent Runtime | **Explicit** |

**M4 note (2026-07-18 WP-EXIT):** Catalog placeholder + Host suite green; Phase M4 marked **DONE**; M5 → **READY**.

## M5 Exit checklist

| # | Criterion | Status |
|---|-----------|--------|
| 1 | AgentRuntime timeout/retry/cost/trace；flag=0 → Legacy L4 | **Done** — WP-M5.1 |
| 2 | 仅 L3 → Supervisor → Builder → TradeIntent（flag 治理） | **Done** — WP-M5.3 |
| 3 | Memory Working/Episodic/Semantic + Read/Write Policy | **Done** — WP-M5.2 |
| 4 | ToolGateway dual-path；禁 Agent→Execution Adapter | **Done** — WP-M5.4 |
| 5 | EvaluationRecord → Evolution 输入；Reflector→Episodic | **Done** — WP-M5.5 |
| 6 | Versioned Proposal/Registry；Propose≠Activate | **Done** — WP-M5.6 |
| 7 | Controlled Pipeline validate→approve→apply/rollback | **Done** — WP-M5.7 |
| 8 | ReplayEngine 只读 Narrative；≠ Simulation / Decision | **Done** — WP-M5.8 |
| 9 | AI Drift 四控制 + 认知事件埋点 | **Done** — WP-M5.9 |
| 10 | Negative Path 五边硬断言；全 flag=0 | **Done** — `test_m5_exit` / `test_m5_negative_paths` |
| 11 | Gap P0-06 / P1-09 / P2-03 / P2-11 更新；board M5=**DONE** | **Done** — WP-EXIT |
| 12 | **Not claimed:** M6；Evolution marketplace；Simulation；`engines/*` 大搬迁；无人值守 Production Activate | **Explicit** |

**M5 note (2026-07-19 WP-EXIT):** Runtime/Memory/Governance/Tools/Eval/Evolution/Replay/Drift behind default-off flags; Phase M5 marked **DONE**.

## PEW Exit (Paper wiring v0) — 2026-07-19

> **Claim:** Paper/Test **Production Event Wiring v0** + **G01-B-Ledger v0** Golden.  
> **Not claimed:** FullStore EventStore spine; Replay PASS; Integration Validation full matrix PASS; live trading readiness.

| # | Criterion | Status |
|---|-----------|--------|
| P1 | `ensure_trade_intent_published` single Application entry; Pipeline ≠ Intent producer | **Done** — PEW-0 |
| P2 | `ensure_outcome_published` + `confirm_and_ensure_outcome`; Pipeline/OMS ≠ Outcome producer | **Done** — PEW-1 |
| P3 | `event.production_event_wiring_v1` default **OFF**; Acceptance Profile A harness **ON** | **Done** — PEW-3 |
| P4 | Exit smoke: Intent → propose → confirm → OMS → Outcome **without** Intent/Outcome glue | **Done** — `tests/integration/test_pew_exit_smoke.py` |
| P5 | Idempotent Intent/Outcome; `pew_v1=0` confirm does not force Outcome | **Done** — PEW-0/1/EXIT tests |
| P6 | **G01-B-Ledger v0** Production Event Golden (no glue; Store Intent/Outcome + Ledger chain) | **Done** — `tests/integration/test_wp_g01b_golden_chain.py` |

## G01-B-Ledger v0 (2026-07-19)

| # | Criterion | Status |
|---|-----------|--------|
| B1 | AnalyzeService Intent publish → Handler.propose → confirm → OMS → Outcome；**无** Intent/Outcome glue | **Done** |
| B2 | Same `correlation_id` across Store Intent/Outcome + Ledger chain | **Done** |
| B3 | Ledger order: TRADE_INTENT → … → POLICY_VERDICT → ORDER_COMMAND → OUTCOME | **Done** |
| B4 | PolicyVerdict → OrderCommand trace; OMS `execute_command` exactly once | **Done** |
| B5 | EventStore reconciles `trade_intent` + `outcome` (v0); Policy/Command **not** required in Store | **Done** (R2 boundary) |
| B6 | **Not claimed:** FullStore; Replay PASS; M6/Plugin/AI; live ready | **Explicit** |

**Remaining gaps (explicit):** Policy/OrderCommand often sync→Ledger only (Obs-E1); G01-A may still use glue for its own suite; Replay not a G01-B gate; ≠ live ready.
