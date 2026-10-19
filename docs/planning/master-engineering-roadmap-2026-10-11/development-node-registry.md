# Development Node Registry — unique source of node counts

> 原始路线图快照：2026-10-11；Revision 1 文档复核：2026-10-12；Revision 2 修订：2026-10-12。25 个唯一 `DEV-xx` 节点；审批/外部条件单列。主里程碑唯一计数，支撑里程碑不重复计数。相关注册表当前为 21 Gates、19 HD 条目。**本轮未运行测试。**

字段：能力范围、状态、实现/证据（分 HEAD/WIP、test source/execution、生产 caller、真实环境）、依赖→下游、Gate、Sprint/并行/优先级、验收/退出、授权/阻塞/风险。`PROD: static` 仅说明源码调用关系，不等于运行时生产证据。

## 节点

### DEV-00 — CI / dependency / governance reproducibility
- **Milestone/scope:** primary_milestone_id=`MS-00`; supporting_milestone_ids=none; Python/OS test matrix、dependency audit、Governance 与安全 WIP 边界。
- **Status/implementation:** `BLOCKED`; workflow 与 `pyproject.toml` 在 HEAD；审计报告依赖锁缺失/同 SHA failures，本轮未查远端最新状态。
- **Evidence:** source `.github/workflows/ci.yml`, `pyproject.toml`; `AUDIT_REPORTED` run `37876304091` (2026-10-10 audit): Linux 3.11/3.12 each 89 failures, dependency audit and Governance failed. Passed subjobs do not cancel them. PROD/LIVE: N/A.
- **Deps → downstream:** `HD-01..05` (scope only) → `DEV-01..24` integration/release evidence
- **Gate / Sprint / parallelization / priority:** `G-01`; `SP-00`; first; can parallel with read-only owner work; P0.
- **Required human decisions:** `HD-01..05` for paths/CI decisions used
- **Production call-chain state:** Not a trade caller; CI state is audit-reported and not a current remote run.
- **Verification method:** Fresh same-SHA CI, pip/dependency audit and Governance results; failure-cluster regression tests.
- **Exit / authorization / risk:** failures have owner and direct cause; approved lock strategy is shared by CI/audit; required matrix passes without weakened assertions, skips, ignored advisory or fabricated history. IMPLEMENT requires maintainer/owner decisions; old remote status is not a new run.

### DEV-01 — ResearchIntent / ResearchUnit / requirement / admission
- **Milestone/scope:** primary_milestone_id=`MS-01`; supporting_milestone_ids=none; bind declared intent, unit, requirement, admission and lock to canonical run.
- **Status/implementation:** `PARTIAL`; HEAD has related contracts/entry points; dirty `canonical_research_entry.py` and other WIP are not HEAD capability; no authorized ResearchRun this task.
- **Evidence:** `src/sigforge/application/canonical_research_entry.py`, `src/sigforge/contracts/l1_research_requirement.py`; historical test-source references in `END-TO-END-MATRIX.md`; no current execution or production E2E proof.
- **Deps → downstream:** `HD-06` → `DEV-02`
- **Gate / Sprint / parallelization / priority:** `G-02`; `SP-A1`; after HD-06; parallel with B1; P0.
- **Required human decisions:** `HD-06`
- **Production call-chain state:** Static entry exists; no current authorized ResearchRun/production evidence.
- **Verification method:** Admission contract integration tests for valid/missing/ambiguous identity; one separately authorized bounded ResearchRun.
- **Exit / authorization / risk:** explicit approved non-protected input; exact requirement/lock/unit identity; missing/ambiguous input fails closed. H03 denial is request-scoped; H04 remains DRAFT; no fresh study without separate approval.

### DEV-02 — Data source / Dataset / closed-candle / PIT identity
- **Milestone/scope:** primary_milestone_id=`MS-01`; supporting_milestone_ids=none; source, timestamps, market scope, gaps, closed candles and dataset bytes identity.
- **Status/implementation:** `PARTIAL`; source/acquisition exists; market-profile/closed-candle changes partly WIP; no data collection/run in this task.
- **Evidence:** `src/sigforge/layer1_data/sources/ohlcv.py`, dataset contracts and `canonical_research_entry.py`; WIP tests reported in `END-TO-END-MATRIX.md`; execution/live proof absent.
- **Deps → downstream:** `DEV-01` → `DEV-03/04/05`
- **Gate / Sprint / parallelization / priority:** `G-02/G-03`; `SP-A1`; sequential with DEV-01; P0.
- **Required human decisions:** `HD-03`, `HD-06`
- **Production call-chain state:** Static acquisition path exists; no current approved collection/runtime.
- **Verification method:** Deterministic dataset manifest/hash, PIT/closed-candle tests on approved fixed input.
- **Exit / authorization / risk:** approved source/time window; manifest/fingerprint reconstructable; timezone, closed bar, missing/duplicate and repair rules explicit; no fabricated universe/fingerprint. Collection requires separate approval.

### DEV-03 — Replay / measurement reproducibility
- **Milestone/scope:** primary_milestone_id=`MS-01`; supporting_milestone_ids=none; run the locked question on exact data and persist deterministic measurement lineage.
- **Status/implementation:** `IMPLEMENTED_NOT_RUN`; replay/evaluator code and tests reported present; current authorized vertical runtime absent.
- **Evidence:** `canonical_research_measurement.py`, ResearchRun/evaluator code and tests referenced in E2E matrix; source scope must be rechecked HEAD/WIP per file; no runtime now.
- **Deps → downstream:** `DEV-01/02` → `DEV-04/05`
- **Gate / Sprint / parallelization / priority:** `G-03`; `SP-A1`; sequential with DEV-02; P0.
- **Required human decisions:** `HD-06` for any new run
- **Production call-chain state:** No current run; tests not executed here.
- **Verification method:** Replay repeatability test plus run-manifest identity comparison.
- **Exit / authorization / risk:** same locked inputs reconstruct the run, metrics/cost/window/version; insufficient outcomes persist honestly. No H03/RG-05/RG-06/WP-2 reruns; new run separately approved.

### DEV-04 — Evidence / EvidenceIdentity / AlphaEvidence binding
- **Milestone/scope:** primary_milestone_id=`MS-01`; supporting_milestone_ids=none; derive evidence from run-owned measurements and bind package, identity and research/economic provenance.
- **Status/implementation:** `PARTIAL`; contracts/producers/tests exist, no current legal fresh evidence chain.
- **Evidence:** `src/sigforge/contracts/evidence_identity.py`, AlphaEvidence/evidence-binding modules, dirty `production_strategy_decision.py`; test sources exist, no producer-to-consumer runtime proof.
- **Deps → downstream:** `DEV-03` → `DEV-05/06/07/10`
- **Gate / Sprint / parallelization / priority:** `G-03/G-04`; `SP-A1`; after DEV-03; P0.
- **Required human decisions:** `HD-01`, `HD-06` for WIP/input
- **Production call-chain state:** Evidence producers exist; end-to-end consumer chain not runtime-verified.
- **Verification method:** Evidence identity positive/mismatch/tamper tests and producer→consumer read-back.
- **Exit / authorization / risk:** authority re-reads exact identity/package/run; Candidate/Certification bindings refer to same evidence. Numeric equality never substitutes for evidence identity; do not synthesize provenance or write qualification records.

### DEV-05 — Claim / Qualification / verdict propagation
- **Milestone/scope:** primary_milestone_id=`MS-01`; supporting_milestone_ids=none; consume exact evidence and produce honest qualification states.
- **Status/implementation:** `IMPLEMENTED_NOT_RUN`; verifier/producer/tests are reported present; no current legal fresh verdict.
- **Evidence:** `src/sigforge/application/qualification_result_verifier.py`, claim/evidence contracts; `docs/system-knowledge/13-evidence-and-claim.md` has an older verified-HEAD header; no runtime this task.
- **Deps → downstream:** `DEV-04` → `DEV-06`
- **Gate / Sprint / parallelization / priority:** `G-03`; `SP-A1`; after DEV-04; P0.
- **Required human decisions:** `HD-06` for new research
- **Production call-chain state:** No fresh valid verdict in this task.
- **Verification method:** Qualification verifier tests for valid, insufficient, unknown and mismatched inputs.
- **Exit / authorization / risk:** exact identity and criterion artifacts re-resolve; UNKNOWN/INSUFFICIENT/FALSIFIED cannot become PASS; no threshold changes or research side effects.

### DEV-06 — Qualification → Candidate / EvidencePackage
- **Milestone/scope:** primary_milestone_id=`MS-02`; supporting_milestone_ids=none; create a canonical Candidate/package only from eligible qualification.
- **Status/implementation:** `IMPLEMENTED_NOT_RUN`; producers, registry and tests reported present; no current qualified input.
- **Evidence:** `src/sigforge/application/candidate_formation.py`, `candidate_registry.py`, certification path cited in audit; no current execution.
- **Deps → downstream:** `DEV-05` → `DEV-07/08/10`
- **Gate / Sprint / parallelization / priority:** `G-04`; `SP-A2`; after DEV-05; P0.
- **Required human decisions:** None beyond the approved upstream qualification
- **Production call-chain state:** No current qualified input/production candidate chain.
- **Verification method:** Candidate producer/store tests from real qualified contract object plus negative exact-binding cases.
- **Exit / authorization / risk:** exact Candidate round-trip; wrong/missing/stale/NOT_QUALIFIED evidence rejects; binding reconstructs to same research lineage. No synthetic production Candidate.

### DEV-07 — Candidate → CertificationDecision
- **Milestone/scope:** primary_milestone_id=`MS-02`; supporting_milestone_ids=none; apply existing certification contract to exact Candidate and evidence package.
- **Status/implementation:** `IMPLEMENTED_NOT_RUN`; contract/path/tests are reported; no valid package-driven result now.
- **Evidence:** `src/sigforge/contracts/certification_decision.py`, certification producer/store paths and `docs/system-knowledge/15-certification-and-economic-binding.md` (historical verification header); no current runtime.
- **Deps → downstream:** `DEV-06` → `DEV-08/10`
- **Gate / Sprint / parallelization / priority:** `G-04`; `SP-A2`; after DEV-06; P0.
- **Required human decisions:** None beyond the existing certification gate and upstream evidence
- **Production call-chain state:** No current package-driven certification result.
- **Verification method:** Certification producer/store tests for package/candidate identity and rejection states.
- **Exit / authorization / risk:** recomputable decision/fingerprint; Candidate/evidence identity matches; refusal, UNKNOWN, expiry or ineligible package remains fail-closed. No threshold changes.

### DEV-08 — Production Strategy Authority grant and lifecycle
- **Milestone/scope:** primary_milestone_id=`MS-02`; supporting_milestone_ids=none; exact Candidate/Certification/StrategyDefinition grant with human grantor, scope and validity.
- **Status/implementation:** `BLOCKED`; authority-related current work includes dirty/untracked WIP; old CI reports missing module/helper in clean HEAD; no verified active grant/current qualified input.
- **Evidence:** `src/sigforge/application/production_strategy_authority.py`; tracked-dirty `production_strategy_registry.py`; `RC-CI-01..03` audit snapshot; no runtime caller proof.
- **Deps → downstream:** `DEV-06/07` + `HD-01` → `DEV-10/11`
- **Gate / Sprint / parallelization / priority:** `G-05`; `SP-A2`; after DEV-06/07 and WIP attribution; P0.
- **Required human decisions:** `HD-01`; human Authority grant remains required by contract
- **Production call-chain state:** Authority WIP/HEAD boundary remains; no verified active grant.
- **Verification method:** Authority registry exact-one/lifecycle tests for active/expired/revoked/mismatch/ambiguity.
- **Exit / authorization / risk:** exactly one active exact-binding grant; missing, stale, revoked, mismatched or ambiguous grant rejects. Grant is human-owned; no WIP integration or authority creation without explicit approval.
### DEV-09 — Authoritative Market snapshot provider and provenance
- **Milestone/scope:** primary_milestone_id=`MS-03`; supporting_milestone_ids=none; typed/versioned Market snapshot source, as-of/freshness and symbol/timeframe/horizon scope for StrategyContext.
- **Status/implementation:** `HUMAN_DECISION_REQUIRED`; reviewed production callers accept passed context but do not prove one canonical provider for orchestration.
- **Evidence:** `strategy_engine/authority.py::evaluate_strategy_authority` accepts caller-supplied market; current `src/sigforge` has no caller of the canonical producer. Trade analysis context is not proven to be authoritative StrategyContext.
- **Deps → downstream:** `DEV-08` + `HD-07/08/09` → `DEV-10/11`
- **Gate / Sprint / parallelization / priority:** `G-06`; `SP-A3`; blocks DEV-10; P0.
- **Required human decisions:** `HD-07`, `HD-09`
- **Production call-chain state:** No approved Market provider wired to canonical orchestrator.
- **Verification method:** Provider contract/schema, as-of freshness and scope mismatch tests.
- **Exit / authorization / risk:** owner approves source identity/version/as-of/freshness and exact market/symbol/timeframe/horizon; missing/stale/conflicting context rejects. No request symbol, wall-clock default, regime fallback or synthetic data as authority.

### DEV-10 — Independent canonical StrategyDecision orchestration
- **Milestone/scope:** primary_milestone_id=`MS-03`; supporting_milestone_ids=none; resolve exact active authority, run StrategyEngine with approved context, bind evidence/economics, call canonical producer/resolver/store and return persisted ID.
- **Status/implementation:** `BLOCKED`; producer in dirty `production_strategy_decision.py`; no production caller found; providers/owner unresolved.
- **Evidence:** `produce_canonical_strategy_decision_from_evidence()` requires evidence identity/package/run/sequence/ledger and exact active authority; `StrategyDecisionStore.write()` checks ID/provenance/collision/idempotency; no orchestration caller in `src/sigforge`.
- **Deps → downstream:** `DEV-04/08/09` + `HD-01/07/08/09` → `DEV-11/12`
- **Gate / Sprint / parallelization / priority:** `G-07/G-19`; `SP-A3`; isolated integration may be prepared earlier, but production activation waits for Phase H handoff and HD-07/08/09/18; P0.
- **Required human decisions:** `HD-01`, `HD-07`, `HD-08`, `HD-09`, `HD-18`
- **Production call-chain state:** No production caller to canonical evidence producer/orchestrator found.
- **Verification method:** Integrated real producer/resolver/store test; do not mock the producer under test; assert zero forbidden writes.
- **Exit / authorization / risk:** positive and zero/multiple/expired authority, scope/evidence/economics mismatch, duplicate/collision and store failure tests; real producer/resolver/store integration; no D7/attempt/Candidate/Certification/Authority side effects. Decision generation grants no execution authority.

### DEV-11 — Persisted Decision ID → canonical TradeIntent (C06) + paper convergence
- **Milestone/scope:** primary_milestone_id=`MS-03`; supporting_milestone_ids=none; preserve user-approved persisted-ID consumer contract and own the paper/candidate persisted-ID convergence deliverable (Revision 2): the `trade_service.py` paper/simulation/candidate branch must consume the persisted canonical `strategy_decision_id` through the same C06 seam, and the legacy `StrategyIntentResolver` dispatch is retired only after the approved target path passes the same fail-closed contract.
- **Status/implementation:** `PARTIAL`; C06 adapter/store and live/testnet `TradeService` resolver are source-connected; paper/candidate branch still dispatches `StrategyIntentResolver` (`trade_service.py:612-614,650`); convergence is planned work, NOT implemented.
- **Evidence:** `production_provenance_assembly.py`, `factory.py`, `strategy_decision_to_intent.py`, `trade_service.py::resolve_canonical_production_intent`; API `TradeRequest` and `/trade` pass through `strategy_decision_id` (`api/app.py:89-95,926-962`). Test source exists; not run this task.
- **Deps → downstream:** `DEV-10` → `DEV-12/13`
- **Gate / Sprint / parallelization / priority:** `G-07/G-08/G-09`; `SP-A3`; persisted ID consumer and paper convergence owner; P0.
- **Required human decisions:** Persisted Decision ID compatibility is fixed (user-approved A direction); no paper-mode exception is registered; `HD-15` applies to execution environment; `HD-18` closes the independent Phase H handoff approval contract
- **Production call-chain state:** Static live/testnet persisted-ID call path exists; no runtime verification; paper branch differs and is the in-scope convergence target.
- **Verification method:** API-to-resolver ID pass-through and C06 tests; invalid IDs stop before OMS/venue; paper-convergence tests assert persisted-ID pass-through, missing/invalid/unparseable/illegal-state rejection before OMS/venue, and absence of an unapproved legacy resolver bypass.
- **Exit / authorization / risk:** ID read-back, provenance/Authority/definition/D7/symbol checks; missing/invalid input rejects before OMS; API ID reaches canonical resolver unchanged. Paper/candidate branch converges to the persisted-ID path under the approved A scope; until convergence, the legacy branch is an explicitly recorded non-compliant remainder (not completion), and convergence tests may not be reported as passing without raw execution results.

### DEV-12 — Policy / Risk / HITL / C07-C08 / attempt admission + D8 execution admission
- **Milestone/scope:** primary_milestone_id=`MS-04`; supporting_milestone_ids=none; require effective D7 and existing policy/risk/human gates before OMS; own the D8 execution-admission wiring deliverable (Revision 2): assemble the eight D8 predicates from their existing single authorities inside the real execution decision path and consume the derived `REAL_TRADING_ELIGIBLE` verdict at an auditable refusal point before OMS/venue submission (`production_execution_eligibility.py::evaluate_production_execution_eligibility` / `current_production_execution_eligibility` provide the fail-closed evaluator; the missing production caller is the deliverable).
- **Status/implementation:** `PARTIAL`; static C06/C07/C08/attempt paths exist; the D8 evaluator exists but has no production caller (bounded `rg` over `src/sigforge` finds only module-internal use and tests); wiring is planned work, NOT implemented.
- **Evidence:** C06 adapter, C07 gate, `production_execution_authorization_verifier.py`, `production_execution_authority.py`, Pipeline; `production_execution_eligibility.py:82-146` (eight-condition derived verdict, all default false, no setter); `tests/test_production_execution_authorization.py` (evaluator tests only); `docs/system-knowledge/41-research-to-production-boundary.md`; not executed now.
- **Deps → downstream:** `DEV-11` → `DEV-13/14`
- **Gate / Sprint / parallelization / priority:** `G-08`; `SP-A4`; no bypass; P0. D8 wiring is a required DEV-12 deliverable; G-08 cannot close from evaluator/test existence alone. Revision 3: the binding predicate→authority mapping is the Gate registry's 'D8 predicate → authority mapping' section; `venue_valid` authority and readiness-state composition are UNKNOWN (tracked as `HD-04c`/`HD-04d`) and stay fail-closed until decided.
- **Required human decisions:** `HD-15` for any runtime execution scenario; integration-boundary approval for where the D8 verdict is consumed (architecture owner; split at Revision 3 acceptance into `HD-04b` integration boundary, `HD-04c` venue_valid authority, `HD-04d` readiness-state composer) is required before production wiring merges; owners remain `UNKNOWN` until those decisions.
- **Production call-chain state:** Static gate paths exist; the D8 verdict is not consumed anywhere in the current execution path; no complete execution runtime evidence.
- **Verification method:** D7/C06/C07/C08 negative-gate and attempt/risk/HITL tests; D8 wiring tests proving (a) missing condition object blocks, (b) any single false predicate blocks before OMS, (c) no CLI/env/config override exists, (d) the refusal point is auditable and precedes OMS/venue; approved positive path only in isolated authorized environment.
- **Exit / authorization / risk:** wrong/missing/expired/revoked D7, exhausted attempt, risk failure, absent HITL, or any false/missing/stale/conflicting D8 condition stops before OMS; approved path has auditable attempt identity and D8 verdict provenance. No auto-confirm, D7 minting, D8 override or venue action.

### DEV-13 — Unique OMS path and isolated paper/simulation vertical chain
- **Milestone/scope:** primary_milestone_id=`MS-04`; supporting_milestone_ids=none; exercise one persisted Decision → Intent → gates → OMS path in an isolated non-venue environment.
- **Status/implementation:** `IMPLEMENTED_NOT_RUN`; OMS/Pipeline/simulation code and tests are present; full strategy-produced persisted Decision chain not verified.
- **Evidence:** `src/sigforge/layer5_execution/` is Frozen Zone; audit has static path evidence; no simulation E2E run here.
- **Deps → downstream:** `DEV-10/11/12` → `DEV-14`
- **Gate / Sprint / parallelization / priority:** `G-09`; `SP-A4`; after DEV-12; P0.
- **Required human decisions:** `HD-15` for the isolated simulation scope
- **Production call-chain state:** Static path to OMS; isolated strategy E2E not run.
- **Verification method:** End-to-end isolated simulation command with execution/outcome records and explicit no-venue assertion.
- **Exit / authorization / risk:** separately approved isolated runtime; persisted ID; positive/negative/recovery path observable; assertions prove no venue call. Frozen Zone code remains unchanged.

### DEV-14 — Venue readiness / Binance lifecycle / testnet authorization
- **Milestone/scope:** primary_milestone_id=`MS-05`; supporting_milestone_ids=none; venue order lifecycle only under explicitly approved environment.
- **Status/implementation:** `HUMAN_DECISION_REQUIRED`; adapter/tests reported present; no venue/runtime proof.
- **Evidence:** E2E matrix and `docs/system-knowledge/21-trade-intent-and-execution.md` are historical sources; no current live evidence.
- **Deps → downstream:** `DEV-12/13` + `HD-15` → `DEV-15/16`
- **Gate / Sprint / parallelization / priority:** `G-10/G-17`; `UNSCHEDULED`; Phase F pilot and its TCA require separate safety approval; P0 after approval.
- **Required human decisions:** `HD-15`
- **Production call-chain state:** No venue/testnet/live path run or authorized.
- **Verification method:** Only after approval: venue-specific test matrix and readiness evidence, separately labeled by environment.
- **Exit / authorization / risk:** explicit environment/keys/scope, readiness and order/fill/cancel/reject/timeout/idempotency coverage; paper/testnet/live labeled separately. No testnet/account/venue/real order without new approval.

### DEV-15 — Execution Truth / OMS-to-venue reconciliation and recovery
- **Milestone/scope:** primary_milestone_id=`MS-05`; supporting_milestone_ids=none; bind order/attempt/venue events to fills/positions and restart recovery without duplication.
- **Status/implementation:** `PARTIAL`; reconciliation/truth components and tests are reported; no lifecycle runtime.
- **Evidence:** static paths in old architecture matrix; service, venue and recovery drill not run.
- **Deps → downstream:** `DEV-14` → `DEV-16`
- **Gate / Sprint / parallelization / priority:** `G-11/G-17/G-18`; `UNSCHEDULED`; after DEV-14; Phase F evidence precedes Phase G decision; high safety risk.
- **Required human decisions:** `HD-10`, `HD-15`
- **Production call-chain state:** No reconciliation/recovery runtime verified.
- **Verification method:** Authorized order/fill reconciliation, restart/idempotency and partial/reject/cancel recovery evidence.
- **Exit / authorization / risk:** exact OMS order/attempt/venue identity reconciles; partial/pending/unknown remains explicit; restart cannot duplicate submit; unresolvable state fails closed. Runtime needs approved venue scenario.

### DEV-16 — Authoritative fill-source verification + fill lifecycle → canonical EconomicSample
- **Milestone/scope:** primary_milestone_id=`MS-06`; supporting_milestone_ids=none; own the G-20 fill-source verifier deliverable (Revision 2) and derive sample from one complete verified lifecycle with provenance, fee, slippage and funding. Verifier deliverables: (a) implement the authoritative verifier contract decided under `HD-10`, binding each fill identity to OMS order/attempt and venue truth/reconciliation including fee/funding source completeness; (b) independent verifier tests separate from sample-builder tests; (c) evidence artifacts bound to fill/order/attempt identity and verifier version; (d) fail-closed handling of missing/partial/unattributable sources. The verifier must not accept `REAL_EXCHANGE_FILL` enum values, `RealFill` object types, synthetic fixtures, storage success or idempotency as source proof; sample building consumes the verifier verdict, not the reverse.
- **Status/implementation:** `IMPLEMENTED_NOT_RUN`; `EconomicSample` contract and `economic_lifecycle.py::build_sample_from_fills` source exist; no independent authoritative fill-source verifier exists (bounded search finds only `admin_fill_correction.py` reconciliation and `trading_runtime.py::ExecutionTruthStartup`, neither of which is the G-20 verifier); no verified actual fill sample.
- **Evidence:** `economic_sample.py` identity includes lifecycle/research binding but not settled numerics/state; `economic_lifecycle.py:199-204` labels `REAL_FILL_SOURCE_KIND` on `RealFill` input (constructor-declared, not independently verified); `tests/test_economic_feedback_store.py:27-41` shows `provenance="REAL_EXCHANGE_FILL"` with `source_kind="test-only"` fixtures; historic tests not run now.
- **Deps → downstream:** `DEV-15` + `HD-10` → `DEV-17/18/19`
- **Gate / Sprint / parallelization / priority:** `G-11/G-20/G-12`; `UNSCHEDULED`; G-20 authoritative fill-source verification precedes G-12; P0 after approval. G-20 implementation/evidence producer is DEV-16; verifier contract/authority decisions remain `HD-10`.
- **Required human decisions:** `HD-10` (verifier contract, authority design and implementation-ownership approval), `HD-15`
- **Production call-chain state:** Sample builder source exists; verifier unimplemented; no actual verified fill-backed sample.
- **Verification method:** Fill-authoritative source-verifier contract tests (positive, mismatched fill/order/attempt, missing venue truth, incomplete fee/funding → fail-closed) independent of lifecycle/sample tests, lifecycle costs/identity tests, then separately approved actual fill proof; G-20 remains open until the source itself is evidenced against venue truth.
- **Exit / authorization / risk:** verifier implementation and its independent tests exist and pass before any sample eligibility claim; source verifier proves actual fill origin against OMS order/attempt and venue truth/reconciliation; exact fill IDs and full economics reconstruct; missing/partial cost or unknown source remains EXCLUDE/FAIL/UNKNOWN and keeps G-20 open. No sample creation or production record write here.

### DEV-17 — Exact EconomicSample content snapshot identity
- **Milestone/scope:** primary_milestone_id=`MS-06`; supporting_milestone_ids=none; bind the precise sample result, since `economic_sample_id` deliberately excludes economics/state/reason.
- **Status/implementation:** `PARTIAL`; untracked `economic_feedback.py` adds full JSON snapshot fingerprint distinct from lifecycle ID.
- **Evidence:** `economic_sample.py::canonical_payload/economic_sample_id`; untracked `sample_snapshot_fingerprint()` and `tests/test_economic_feedback_store.py` definitions cover same lifecycle ID with changed economics; not executed.
- **Deps → downstream:** Existing EconomicSample contract + `HD-01` (WIP scope) → `DEV-18`
- **Gate / Sprint / parallelization / priority:** `G-12`; `SP-B1`; isolated synthetic tests; P1.
- **Required human decisions:** `HD-01` for WIP acceptance; `HD-10` before production sample use
- **Production call-chain state:** WIP only; no production caller.
- **Verification method:** Synthetic temp-sample tests that change economics/state/reason under same lifecycle identity and detect content fingerprint changes.
- **Exit / authorization / risk:** changes/tampering of economics/state/reason alter snapshot identity; stored read-back matches exact payload. Synthetic inputs (including fixtures whose enum says `REAL_EXCHANGE_FILL` but `source_kind="test-only"`) are test-only and cannot satisfy G-20 or become production economic truth.

### DEV-18 — Finding / pending Intent typed persistence, idempotency and recovery
- **Milestone/scope:** primary_milestone_id=`MS-07`; supporting_milestone_ids=`MS-06`; atomically persist Finding and a non-dispatchable pending Intent in explicit SQLite path.
- **Status/implementation:** `PARTIAL`; untracked store includes append-only constraints, explicit path, atomic transaction, unique IDs, link checks and retry behavior.
- **Evidence:** `economic_feedback_store.py::record_sample/find_finding/find_intent/pending_intents`; untracked tests define 12 cases including idempotency, collision, rollback/retry, concurrent duplicate and pending status; no test run/caller found.
- **Deps → downstream:** `DEV-17` → `DEV-19/20`
- **Gate / Sprint / parallelization / priority:** `G-12`; `SP-B1`; parallel with DEV-17 after WIP acceptance; P1.
- **Required human decisions:** `HD-01` for WIP/test scope; `HD-10/11` before production integration
- **Production call-chain state:** WIP SQLite persistence only; no production caller/release.
- **Verification method:** Isolated SQLite duplicate/collision/concurrency/rollback/read-back tests; no production database path.
- **Exit / authorization / risk:** exact duplicate idempotent; changed same-ID payload rejects; partial failure rolls back and retry recovers; records round-trip; Intent remains `PENDING_HUMAN_REVIEW`. Append-only store is not automatically an outbox/scheduler.

### DEV-19 — EvaluationFinding owner and canonical source linkage
- **Milestone/scope:** primary_milestone_id=`MS-06`; supporting_milestone_ids=`MS-07`; distinguish economic Evaluation finding from legacy Research Evaluation and Evolution proposal.
- **Status/implementation:** `PARTIAL`; read-only `economic_evaluation_boundary.py` exists; WIP store calls boundary projection, but owner and production caller remain unresolved.
- **Evidence:** source boundary and tests; stale `EVALUATION-EVOLUTION-PLANE.md` is verified at `903bbe9` (2026-09-29), not current; audit found no confirmed production caller.
- **Deps → downstream:** `DEV-16/18` + `HD-11` → `DEV-20`
- **Gate / Sprint / parallelization / priority:** `G-12`; `UNSCHEDULED` for production linkage (offline projection tests may be included in SP-B1); supporting milestone `MS-07`; P1.
- **Required human decisions:** `HD-11`
- **Production call-chain state:** Boundary source exists; no confirmed production Finding caller/owner.
- **Verification method:** Boundary-policy/source identity contract test plus owner-approved call-site integration.
- **Exit / authorization / risk:** one accountable source/identity per finding/evaluation/evolution fact; sample snapshot, boundary/policy version and reasons re-resolve; no trade authorization or automatic research.

### DEV-20 — Human review identity, authorization and release record
- **Milestone/scope:** primary_milestone_id=`MS-07`; supporting_milestone_ids=none; append-only explicit pending→reviewed/released/rejected transition with authenticated reviewer.
- **Status/implementation:** `HUMAN_DECISION_REQUIRED`; current untracked Intent hard-codes pending status and null review/release refs; store intentionally has no release method.
- **Evidence:** `EconomicFeedbackIntentV1`; user-approved per-item review principle does not define reviewer identity, roles, evidence or release schema.
- **Deps → downstream:** `DEV-18` + `HD-13` → `DEV-21`
- **Gate / Sprint / parallelization / priority:** `G-13`; `UNSCHEDULED`; blocked on reviewer contract.
- **Required human decisions:** `HD-13`
- **Production call-chain state:** No review/release caller or adapter.
- **Verification method:** Reviewer authentication, authorization, append-only transition/replay tests.
- **Exit / authorization / risk:** verified reviewer/auth evidence, reason/time, immutable transition and release scope; unauthorized/replayed/wrong identity rejected. No reviewer fabrication or auto-release.

### DEV-21 — Explicit target resolution → canonical ResearchIntent / scheduler entry
- **Milestone/scope:** primary_milestone_id=`MS-07`; supporting_milestone_ids=none; resolve hypothesis/unit/symbol/timeframe/bars/source explicitly and dispatch only through approved canonical Research entry.
- **Status/implementation:** `HUMAN_DECISION_REQUIRED`; current optional target basis is `UNVERIFIED`; no production store/scheduler caller established.
- **Evidence:** untracked `EconomicFeedbackTargetBasisV1`; `economic_evaluation_boundary.py::research_intent_for_finding` is an adapter, not a confirmed caller to canonical entry.
- **Deps → downstream:** `DEV-19/20` + `HD-12/14` → `DEV-01` of next authorized generation
- **Gate / Sprint / parallelization / priority:** `G-14`; `UNSCHEDULED`; blocked on target/scheduler authorization.
- **Required human decisions:** `HD-12`, `HD-14`
- **Production call-chain state:** No production scheduler/canonical Research caller.
- **Verification method:** Explicit mapping resolution and release→canonical admission integration; no dispatch in preauthorization tests.
- **Exit / authorization / risk:** authoritative mapping fingerprint, explicit scope/source, audited reviewer release and same identity into canonical entry; duplicate/retry safe; no registry-order/default selection. No research/scheduler call until separate approval.

### DEV-22 — Canonical read-only lifecycle API/UI
- **Milestone/scope:** primary_milestone_id=`MS-08`; supporting_milestone_ids=none; owner-backed projection for Research→Qualification→Authority→Decision→ExecutionTruth.
- **Status/implementation:** `PARTIAL`; static API/UI exists but no verified lifecycle timeline or route-level auth contract.
- **Evidence:** `src/sigforge/api/app.py`, `src/sigforge/ui/static/app.js`; 2026-10-10 UI audit; no service/browser tests executed in this task.
- **Deps → downstream:** `DEV-05/08/11/15` + `HD-16` → read-only status projection
- **Gate / Sprint / parallelization / priority:** `G-15`; `SP-UI1`; conditional, off critical path; P2.
- **Required human decisions:** `HD-16`
- **Production call-chain state:** Static API/UI exists; canonical lifecycle projection not verified.
- **Verification method:** API/UI auth, ID lineage, empty/UNKNOWN/error and browser tests with no side-effect controls.
- **Exit / authorization / risk:** authenticated read-only DTO returns canonical ID/source/status/time/reason; UNKNOWN/error distinct; UI does not calculate qualification or authority and cannot trade/release; auth/empty/error/browser paths verified.

### DEV-23 — Offline model/product-reference evaluation
- **Milestone/scope:** primary_milestone_id=`MS-08`; supporting_milestone_ids=none; compare approved model use cases/baselines; Hyper-Alpha-Arena only UX reference.
- **Status/implementation:** `DEFERRED`; external refs are dated 2026-10-10; no SigForge benchmark or current license review.
- **Evidence:** `EXTERNAL-REFERENCES.md`, `MODEL-AND-RESEARCH-PLATFORM.md`; no model downloaded/run or legal determination.
- **Deps → downstream:** `DEV-01..04` + `HD-17` → research-only model evaluation
- **Gate / Sprint / parallelization / priority:** `G-16`; `UNSCHEDULED`; model/data/legal approval required; P2.
- **Required human decisions:** `HD-17`
- **Production call-chain state:** No model or live environment evidence.
- **Verification method:** Approved reproducible benchmark against naive/current baseline, license/privacy review and resource measurements.
- **Exit / authorization / risk:** approved target/horizon/license/privacy/cost; same legitimate snapshot, naive/current baselines and time split; reproducible model/version/metrics. No inference, download, external data transmission or service cost without separate authorization; never writes Authority.

### DEV-24 — Cross-cutting auditability, API security and recovery
- **Milestone/scope:** primary_milestone_id=`MS-00`; supporting_milestone_ids=none; traceability, reasons, access boundaries, no-bypass, idempotency, recovery and observability.
- **Status/implementation:** `PARTIAL`; components are present/reported, but no full security/recovery runtime exercise.
- **Evidence:** `production_provenance_assembly.py`, API, Pipeline/OMS; audit `N22/SF-OPS-001`; no current operation/test evidence.
- **Deps → downstream:** Cross-cutting control for `DEV-00/11..23`; no implicit prerequisite; reverify each milestone
- **Gate / Sprint / parallelization / priority:** `G-01/G-08/G-11/G-15`; `SP-00` then recurring per milestone; cross-cutting; P0 safety.
- **Required human decisions:** `HD-04` and applicable API/execution decisions `HD-15/16`
- **Production call-chain state:** Some source gates exist; full security/recovery runtime not verified.
- **Verification method:** Cross-cutting negative auth, audit reason, duplicate submit, restart/recovery and reconciliation tests.
- **Exit / authorization / risk:** reject/UNKNOWN/expiry/duplicate/partial-failure/restart have audit reason and no unauthorized effect; route roles/scopes and reconciliation verified where separately authorized. Frozen Zone remains zero tracked diff.

## Registry totals (mechanically countable by `DEV-` headings)

- **Development nodes:** 25 (`DEV-00`–`DEV-24`), each with exactly one `primary_milestone_id`; supporting references do not duplicate counts. `DEV-18`: primary `MS-07`, supports `MS-06`; `DEV-19`: primary `MS-06`, supports `MS-07`.
- **`BLOCKED`:** 3 (`DEV-00`, `DEV-08`, `DEV-10`).
- **`HUMAN_DECISION_REQUIRED`:** 4 (`DEV-09`, `DEV-14`, `DEV-20`, `DEV-21`).
- **Primary Sprint mapping `UNSCHEDULED`:** 7 (`DEV-14`, `DEV-15`, `DEV-16`, `DEV-19`, `DEV-20`, `DEV-21`, `DEV-23`).
- No `COMPLETE_VERIFIED` node; no node has current `PRODUCTION_CHAIN_VERIFIED` or `LIVE_ENVIRONMENT_VERIFIED` evidence.
- Revision 2 scope extensions (DEV-11 paper persisted-ID convergence, DEV-12 D8 execution-admission wiring, DEV-16 G-20 fill-source verifier) do not change node, milestone or sprint counts.
