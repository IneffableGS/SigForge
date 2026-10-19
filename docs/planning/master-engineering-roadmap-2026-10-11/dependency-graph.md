# Dependency Graph and E2E Edge Coverage

> 设计口径：能力准备依赖与生产授权/激活偏序分开记录。测试/模块存在不能关闭Gate；feedback返回下一研究代际时以 `[n+1]` 标识，不能形成同代调度环。DEV 计数按节点注册表唯一 `primary_milestone_id`，支撑引用不重复计数。

## Capability preparation DAG（不等同生产启用）

```mermaid
flowchart LR
  M0[MS-00 CI / WIP / governance] --> M1[MS-01 Research → Evidence → Qualification]
  HD06{HD-06 approved non-protected slice} --> M1
  M1 --> M2[MS-02 Candidate → Certification → Authority]
  M2 --> M3[MS-03 StrategyContext / canonical Decision preparation]
  HD07{HD-07 Market provider} --> M3
  HD08{HD-08 Risk provider} --> M3
  HD09{HD-09 composition owner} --> M3
  M3 --> M4[MS-04 persisted-ID / C06-C08 / isolated OMS simulation prep]
  HD15{HD-15 exact environment/pilot scope} --> M4
  M4 --> M5[MS-05 venue lifecycle / ExecutionTruth preparation]
  M5 --> M6[MS-06 sample / Evaluation]
  HD10{HD-10 fill verifier} --> M6
  HD11{HD-11 evaluation owner} --> M6
  M6 --> M7[MS-07 pending feedback / reviewed release preparation]
  HD12{HD-12 target mapping} --> M7
  HD13{HD-13 reviewer auth} --> M7
  HD14{HD-14 scheduler/dispatch scope} --> M7
  M7 --> NEXT[ResearchIntent[n+1] → canonical admission]
  HD01{HD-01 WIP scope} --> M0
  HD02{HD-02 lock policy} --> M0
  HD03{HD-03 test fixtures/network} --> M0
  HD04{HD-04a..d architecture/authority boundary owner} --> M0
  HD05{HD-05 P5 disposition} -. governance readiness only .-> M0
  M1 -. read DTO only after status ownership/auth .-> M8[MS-08 read-only API/UI]
  HD16{HD-16 API access model} --> M8
  M1 -. approved snapshot/baseline only .-> MOD[MS-08 model evaluation]
  HD17{HD-17 data/license/eval approval} --> MOD
  HD01 --> B1[SP-B1 DEV-17/18 synthetic persistence tests]
  TEMP[explicit temporary test store + synthetic-only fixtures] --> B1
```

MS-03/MS-04 code and isolated integration tests may be prepared before later human production gates. This DAG is engineering capability order only; it never means venue/mainnet permission or phase-gate closure.

## Adopted production activation partial order (Phases E–I)

```mermaid
flowchart LR
  E[G-04 Phase E: Certification decision] --> F[G-17 Phase F: Human Pilot + TCA]
  HD15{HD-15 pilot/environment authorization} --> ENV[G-10 exact environment + --confirm-live]
  ENV --> F
  F --> G[G-18 Phase G: Production Qualification decision]
  HD19{HD-19 production qualification decision} --> G
  G --> H[G-19 Phase H: Strategy Handoff approval]
  HD18{HD-18 authorized handoff approver/record} --> H
  H --> I1[G-07 Phase I: canonical StrategyDecision production activation]
  I1 --> I2[G-08 Phase I: D7/C06/C07/C08 + D8 execution admission]
```

`G-17` remains `BLOCKED`: the adopted Phase F precedes Phase H/I, while current production boundary document 41 requires persisted canonical Decision and D8's canonical-provenance/TradeIntent conditions for production execution. No approved Phase-F caller/exception or formally superseding phase decision was found in the bounded sources. Do not add an invented edge, manual bypass, or alpha interpretation. `HD-15` must settle the exact authorized Phase-F route or initiate a formal superseding decision; until then F is not executable. `--confirm-live`, D8, D7 and human order authorization are distinct, cumulative requirements. Revision 2: the formal resolution requires a superseding/exception decision artifact (issuer, authorized route, relation to doc-41 preconditions, validity/revocation, downstream binding) registered as `HD-15c`; until that artifact exists, `G-17` and any Phase-F mainnet execution stay blocked. Revision 3: `HD-19` registers the Phase-G production-qualification decision contract (distinct from `HD-18`); its owner/artifact schema remain undefined, so `G-18` stays BLOCKED.

`G-20` (authoritative fill-source verification) precedes `G-12` (EconomicSample content/evaluation acceptance). The B1 synthetic store path does not close either real-source prerequisite or research-release gate.

## Node-level edges

- `DEV-00 → DEV-01..24` for integration/release evidence; this does **not** prohibit independent read-only contract work or separately scoped B1 persistence tests.
- `DEV-01 → DEV-02 → DEV-03 → DEV-04 → DEV-05 → DEV-06 → DEV-07 → DEV-08`.
- `DEV-04 + DEV-08 + DEV-09 + approved exact context → DEV-10 → DEV-11 → DEV-12 → DEV-13`; production caller activation additionally waits on `G-19`, while isolated preparation can precede it. Revision 2: `DEV-11` also owns paper/candidate persisted-ID convergence (verified by `G-09`); `DEV-12` also owns the D8 execution-admission wiring with an auditable pre-OMS refusal point (producer of `G-08`).
- Actual-fill chain: `DEV-13 + separately approved venue scope → DEV-14 → DEV-15 → DEV-16 → DEV-19`. `DEV-17 → DEV-18` may be tested independently using clearly synthetic temporary fixtures; this does not assert fill provenance. `DEV-18` primary milestone is MS-07 and supports MS-06; `DEV-19` primary is MS-06 and supports MS-07; these are cross-milestone references, not duplicated DEV nodes.
- `DEV-15 + HD-10 → G-20 → G-12`; only after independently verified fill source may a production EconomicSample feed evaluation. `DEV-16/17/18` synthetic/source-structure tests cannot close G-20. Revision 2: the G-20 verifier implementation and its independent tests are `DEV-16` deliverables; `HD-10` decides the verifier contract/authority.
- Production Evaluation linkage: `DEV-16 + DEV-18 + HD-11 → DEV-19 → DEV-20 → DEV-21 → DEV-01[n+1]`; human review/target/scheduler approval remains required, no auto dispatch.
- `DEV-22` reads stable canonical sources but does not own state; it can be prepared after DTO/auth is assigned and does not gate the production chain.
- `DEV-23` depends on authorized reproducible Research inputs/baselines and model/data/license approval; it is not on A/B production critical path.
- `DEV-24` is cross-cutting and must be rechecked at C06/C08, API, persistence, recovery and feedback gates.

## Per-edge evidence ledger

| Edge / boundary | Source implementation | Tests or recorded test evidence | Production caller status | Runtime status |
|---|---|---|---|---|
| Research intent→admission→run | entry/admission/lock modules; some relevant tracked WIP | tests referenced in E2E matrix; not run in this revision | static entry exists; clean-HEAD WIP split remains | no current authorized run |
| Run→Evidence/Qualification | evidence/identity/qualification producers | source/tests reported; CI identity groups failed historically | exact end-to-end caller not demonstrated | no current fresh verdict |
| Qualification→Candidate→Certification→Authority | producers/registries and authority-related WIP | failure groups and unit test sources exist | authority path partly absent from CI HEAD per 2026-10-10 audit | no valid current grant |
| Phase E→F→G→H→I production activation | adopted roadmap Phase E–I; Gates G-04/G-17/G-18/G-19/G-07/G-08 | no raw current execution evidence; this revision runs no tests | Phase-F D8-compatible caller unresolved; D8 production caller not found in bounded `src/sigforge` search | all applicable production gates NOT PASSED/BLOCKED |
| D8→execution decision before OMS | `production_execution_eligibility.py`; eight-condition derived fail-closed verdict | `tests/test_production_execution_authorization.py` has evaluator tests; not run now | bounded source search found only module-internal evaluator path and tests, no TradeService/OMS production caller; Revision 2 assigns the wiring deliverable to `DEV-12` (unimplemented) | no execution decision integration evidence |
| `--confirm-live`→mainnet startup guard | `cli/analysis.py` CLI parser/caller→`live_preflight.py`; `factory.py::resolve_environment_credentials()` validates the passed flag | startup rejection path exists in source; tests not run in this revision | static startup parameter flow exists; not runtime-verified | no approved mainnet run |
| Engine→canonical producer→DecisionStore | producer WIP, store/resolver source | test source exists, including untracked VS-01 test file; original full-canonical T8 name not found in current bounded test search | no production caller found for canonical evidence producer | not run |
| API→TradeService persisted ID→C06 | API `TradeRequest` passes ID; factory assembles adapter; live/testnet `TradeService` calls resolver; paper branch uses `StrategyIntentResolver` | relevant test sources exist/dirty; no run now | static path confirmed only for live/testnet ID consumer; paper contract diverges | not runtime-verified; paper convergence Gate open |
| C06/D7→C07/C08→OMS | source and adapters/gates; static call path in audit | tests/CI historically reported; current revision runs none | static path to OMS exists | no local E2E / venue evidence |
| venue fill→ExecutionTruth→EconomicSample | `economic_lifecycle.py` consumes `RealFill`; test fixture marks source `test-only` | contract/store test source exists; synthetic | source path exists; independent authoritative source verifier/production run unverified; Revision 2 assigns the verifier deliverable to `DEV-16` (unimplemented) | no real fill proof |
| sample→finding→pending intent | boundary/store WIP; boundary checks type, identity, lifecycle, state, provenance class and economics completeness | 12 test definitions in untracked test file; not executed | store has no production caller in bounded `src/` search | no production persistence |
| reviewed intent→research entry | adapter and research entry separately exist | M24 tests assert adapter output per historical audit | no confirmed production scheduler caller | blocked/not run |

## Human decisions/external waits do not become engineering dependencies silently

- H03 request is blocked only for that request; its old Gate A/LOCK is not permission for a new run.
- User-approved `A` and `B` fix direction, not providers, owner, fill verifier, target map, reviewer, scheduler or execution scope.
- P5 missing-day chain is an independent readiness/governance condition; no history backfill. Research Evaluation does not wait for feedback-release decision; feedback to a next ResearchIntent does.
- Research qualification is not a direct execution precondition except the existing CERTIFIED→Authority binding described by document 41.
- No same-generation production activation may bypass E→F→G→H→I. A/B offline work may proceed in parallel only after its own scope/isolation conditions; no production Gate is thereby closed.

## Cycle check

Capability DAG and production activation partial order are separately acyclic. The only return edge is explicit `ResearchIntent[n+1]` after authorized human review and canonical admission; it is not a same-generation edge. If feedback target/reviewer/release/scheduler authorization is absent, lineage ends at a durable pending/rejected record; no scheduler is implied.
