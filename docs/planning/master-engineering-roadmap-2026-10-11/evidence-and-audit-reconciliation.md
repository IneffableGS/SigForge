# Evidence and Audit Reconciliation

> 当前快照日期 2026-10-11。状态分类：源码在HEAD/WIP、测试源、测试执行、生产调用链、真实环境分别记录；旧DRAFT审计不是审批，历史报告不是本轮执行。

## 1. Git / worktree facts

| Claim | This-turn evidence | Classification / limit |
|---|---|---|
| Repo/branch/HEAD | `D:\SigForge`, `master`, `139eef6ea6acc46680540503c587b11ab99b99c9` | `CURRENTLY_VERIFIED`; local only; not a fresh remote query |
| Worktree | 36 tracked dirty + 261 untracked file paths, 0 staged, 297 Git-visible entries; SHA-256 `c8cb47c20503a1dc40af3ead84bb1efc369cafb3afcf3192f1c97250a8de923b` | `CURRENTLY_VERIFIED`; exact porcelain paths in `baseline-worktree-manifest.md`; ignored paths excluded |
| Target directory | `master-engineering-roadmap-2026-10-11` absent before first write | `CURRENTLY_VERIFIED`; this roadmap and manifest are the only new files |
| Frozen Zone | 6 documented path groups returned no tracked/untracked Git-visible entries | `CURRENTLY_VERIFIED` at snapshot; ignored contents not covered |
| `.venv` / `.env` | Not inspected or changed | `CURRENTLY_VERIFIED` by action boundary; not an assertion about ignored contents |
| `git diff --check` before document writes | exit 2 at preexisting `AGENTS.md:199 new blank line at EOF`; many CRLF replacement warnings | `CURRENTLY_VERIFIED`; no cleanup attempted |

## 2. Existing audit directories actually enumerated/read

### `docs/planning/system-wide-audit-2026-10-10/` — 11 files

`README.md`, `AUDIT-CALIBRATION.md`, `SYSTEM-STATUS.md`, `END-TO-END-MATRIX.md`, `ISSUE-REGISTER.md`, `RECOVERY-ROADMAP.md`, `SESSION-HANDOFF.md`, `CI-DEPENDENCY-AUDIT.md`, `CI-ROOT-CAUSE-REGISTER.md`, `ARCHITECTURE-AND-FRONTEND.md`, `EXTERNAL-REFERENCES.md`.

Use: DRAFT/not-approved evidence; baseline `139eef6…`; 22-node static matrix; latest recorded audit CI/Governance snapshot run `37876304091`/`37876304122`; 89 identical Linux failure node IDs in 3.11/3.12, dependency advisory and Governance findings; no complete system runtime proof. The CI report is dated and this task did not check for a newer remote run. It reports producer/evidence identity issues and no confirmed production caller for the Economic Evaluation→ResearchIntent path. H03 denial is request-specific.

### `docs/planning/system-wide-foundation-review-2026-10-10-01/` — 15 files

`README.md`, `AUDIT-METHODOLOGY.md`, `BASELINE-AND-PROTECTION.md`, `SYSTEM-INTENT-AND-TARGET-ARCHITECTURE.md`, `CURRENT-ARCHITECTURE-AND-CAPABILITY-MATRIX.md`, `CONTRACT-AND-STATE-AUTHORITY-AUDIT.md`, `DATA-AND-REPRODUCIBILITY.md`, `TEST-CI-SECURITY-AND-OPERATIONS.md`, `MODEL-AND-RESEARCH-PLATFORM.md`, `BACKEND-API-AND-FRONTEND.md`, `ISSUE-REGISTER.md`, `TARGET-DEVELOPMENT-ROADMAP.md`, `DECISIONS-AND-OPEN-QUESTIONS.md`, `CODEX-ENGINEERING-GUIDE.md`, `FINAL-DELIVERY-AND-CHANGE-MANIFEST.md`.

Use: DRAFT/non-authorizing architecture and risk facts, 9 proposed readiness stages, WIP/CI/security/model/UI decisions. Its `242 untracked` is a prior-time snapshot; current this-turn count is 261. Its owner questions are not approvals.

Both directories were present before this task and were not edited; all listed documents were read. Current source claims are separately marked by path and HEAD/WIP scope; untracked audit documentation is not promoted to HEAD evidence.

## 3. Other authority/roadmap sources

| Source | Finding used | Reconciliation |
|---|---|---|
| User-approved Sprint B A/B decisions in this session | Independent StrategyDecision orchestration; persisted-ID consumer; human-per-item economic release; no auto research | Treated as fixed task constraints, not reopened. No formal standalone ADR for provider/owner choices was located in the reviewed planning material. |
| `docs/governance/2026-09-sigforge-development-roadmap.md` | Adopted 2026-09 phased ordering and its own Human Gates | Preserved compatible dependency/gate discipline; its older phase/runtime statuses are not used as current completion evidence. |
| `docs/superpowers/specs/2026-08-29-sigforge-master-execution-guide.md`; `docs/superpowers/plans/2026-09-22-c06-strategy-decision-to-trade-intent.md` | Prior approved design / C06 consumer plan | Treated as historical scope evidence; does not authorize current trades or resolve new provider/feedback owners. |
| `docs/system-knowledge/README.md`, 13–15, 20–21, 30, 32, 41, `ECONOMIC-EVALUATION-BOUNDARY.md`, `EVALUATION-EVOLUTION-PLANE.md` | Identity, human, execution and economic boundaries | Several headers are verified at `6068a87` or `903bbe9`, earlier than current HEAD; used as contract/navigation context, not current runtime proof. Document 41 keeps research qualification distinct from direct execution preconditions except certified Authority binding. |

## 4. Sprint A/B current-state cross-check

### A — canonical decision orchestration

- **Current source scope:** `production_strategy_decision.py`, `strategy_engine/authority.py`, `production_strategy_registry.py` are tracked dirty WIP. `StrategyDecisionStore`, `production_provenance_assembly.py`, `StrategyDecisionToTradeIntentAdapter`, `factory.py`, `TradeService` and API route were read for the current static seam.
- **Verified source facts:** canonical producer requires exact evidence/package/run/sequence/ledger inputs and resolves active Authority; DecisionStore validates canonical ID/fingerprint/provenance, idempotently returns exact duplicate and rejects ID collision. The API forwards `strategy_decision_id`. Live/testnet TradeService requires the persisted ID and C06 verifies identity and D7 before yielding TradeIntent.
- **Caller boundary:** bounded `rg` over `src/sigforge` found no caller to `produce_canonical_strategy_decision_from_evidence()` and no caller to `decide_with_canonical_authority()`. `evaluate_strategy_authority()` callers in existing cycle/resolver do not prove canonical producer wiring. Production orchestration remains `BLOCKED`.
- **Context gap:** Market/Risk passed to engine are caller inputs; no approved single Market/Risk provider, freshness/as-of/scope contract or composition owner was verified. Paper-mode TradeService has a distinct `StrategyIntentResolver` path, unlike the live/testnet persisted-ID path.
- **Test evidence:** `tests/test_vs01_canonical_producer.py` is untracked WIP. Current search found `test_t8_unbound_research_evidence_not_persisted`, not the earlier referenced `test_t8_full_canonical_decision`; we did not infer why or run either. Historical A `114 passed` is only an execution/handoff-reported number; original raw run report was not found in the bounded document search.

### B — economic feedback persistence

- **Current source scope:** untracked `src/sigforge/contracts/economic_feedback.py`, `src/sigforge/application/economic_feedback_store.py`, `tests/test_economic_feedback_store.py`.
- **Verified source facts:** `EconomicSample.economic_sample_id` binds lifecycle/research interpretation, not settled economics/state/reason. WIP adds a fingerprint over the full serialized sample; finding identity carries boundary/policy/source identity; pending intent references finding/sample and remains `PENDING_HUMAN_REVIEW`. Store uses explicit SQLite path, append-only triggers, unique keys, transaction and recovery checks; target basis is unverified.
- **Caller boundary:** bounded source search found no production consumer of `record_sample()` and no Research scheduler/release caller. No actual fill source verifier, reviewer authorization or target resolver owner was identified.
- **Test evidence:** 12 test definitions exist in untracked `tests/test_economic_feedback_store.py`; not executed this task. Historical B `62 passed` is only execution/handoff-reported; raw result not found in the bounded doc search. No production feedback loop is claimed.

### Bounded report search

Searched planning/audit/reconstruction/governance docs for Sprint A/B execution terms and test counts; no standalone current Sprint A/B raw execution report was located in those bounded areas (one unrelated historic `62 passed` hit was found). This is a search boundary, not proof no report exists elsewhere. Missing raw result remains `UNKNOWN`.

## 5. Evidence-level reconciliation

| Level | Current result |
|---|---|
| Source exists | Many relevant modules/contracts exist; scope must be marked HEAD vs tracked/untracked WIP per file. |
| Test source exists | Tests exist for canonical producer, C06, evaluation boundary and WIP feedback store; some test files are dirty/untracked. |
| Test executed | **Not run in this task.** Prior handoff counts remain `EXECUTION_REPORTED`, not current `TEST_VERIFIED`. |
| Production source call chain | API→persisted-ID consumer/C06 source edge is present for live/testnet; canonical Decision producer has no caller; feedback store has no caller. |
| Production chain verified | None in this task. Static source edge is not runtime verification. |
| Real environment | No current ResearchRun, venue/testnet order, real fill, economic sample or live strategy trade evidence. |

## 6. Prohibited evidence upgrades

No Gate A/LOCK, H03 report, historical run, synthetic fixture, source module, passed unit test count, WIP artifact, CI subjob or StrategyDecision ID is upgraded into a new study approval, Candidate/Certification/Authority, D7 grant, Economic truth or production trading permission.

## 7. Revision 1 bounded recheck — 2026-10-12

### Current worktree delta from preserved baseline

- Current local `HEAD`/branch remain `139eef6ea6acc46680540503c587b11ab99b99c9` / `master`; current status is 36 tracked dirty, 271 untracked, 0 staged (307 entries). The original 2026-10-11 manifest records 36/261/0 (297); the +10 untracked entries are exactly the 10 files in this roadmap directory. The manifest itself was not modified.
- Frozen Zone paths listed in the manifest still have no Git-visible tracked/untracked entries at current check. Ignored contents were not inspected. `.venv` and `.env` were not accessed.

### D8, mainnet confirmation, and Phase F/G/H/I

- Current source `src/sigforge/application/production_execution_eligibility.py` defines `evaluate_production_execution_eligibility()` and `current_production_execution_eligibility()`; all eight conditions default false and the verdict is derived, not an authority. A bounded `rg` over `src/sigforge` found only module-internal use plus test references in `tests/test_production_execution_authorization.py`; no TradeService/OMS production caller was found. That search boundary is not proof about uninspected external deployments; D8 runtime composition stays `UNKNOWN/BLOCKED`.
- `src/sigforge/cli/analysis.py` exposes `serve-trading --env mainnet --confirm-live`, passes the boolean to `run_live_preflight`, and the trading factory passes it to `validate_environment_consistency()` through `resolve_environment_credentials()`. This is a statically visible startup guard, not proof that the D8 verdict reaches execution admission or that mainnet has run. The two conditions are cumulative and non-substitutable.
- `docs/governance/2026-09-sigforge-development-roadmap.md` explicitly orders Phase E Certification → F Human Pilot Mainnet/TCA → G Production Qualification → H Strategy Handoff approval → I StrategyDecision→TradeIntent. A bounded search of `docs/governance`, the named post-A2 recalibration material and the 2026-09-26 human-gate audit found no formal superseding phase-order decision. This is a bounded negative search only.
- The Phase F caller/order-path compatibility with current `docs/system-knowledge/41-research-to-production-boundary.md` (persisted canonical Decision, effective D7, C06/C07/C08, attempt, venue readiness, human approval, plus mainnet confirmation and D8) remains unresolved. No historical manual round-trip is used as strategy eligibility or alpha evidence.

### Persisted ID and synthetic fill boundaries

- Current `src/sigforge/application/trade_service.py::TradeService.trade()` dispatches `live`/`testnet` to `_trade_from_canonical_production_decision()` and `resolve_canonical_production_intent()` with `strategy_decision_id`; the paper/candidate branch still resolves through `StrategyIntentResolver`. The route is source inspection only; no execution test was run. Planning Gate G-09 now requires the approved persisted-ID path, invalid/missing fail-closed behavior before OMS/venue, and excludes legacy-only tests as acceptance.
- Current WIP `tests/test_economic_feedback_store.py::_sample()` uses synthetic IDs and `source_ref.source_kind="test-only"` while its enum field is `REAL_EXCHANGE_FILL`. `evaluate_economic_evaluation_boundary()` checks canonical sample type/identity, lifecycle, provenance-class consistency, state and economics completeness; `economic_feedback_store.py::record_sample()` projects that boundary and persists Finding/Intent. Neither is an authoritative OMS/venue fill-source verifier. No fixture, test source, or successful persistence is upgraded to real Economic truth.

### Verification boundary

- No tests, builds, research, data acquisition, inference, service, testnet, venue or trading were run in this roadmap-only revision. Original Sprint A `114 passed` / B `62 passed` remain historical `EXECUTION_REPORTED`, not current `TEST_VERIFIED`.
- This is planning/evidence reconciliation only. It establishes Gate criteria and current blockers; it does not close any production Gate, create a production authorization, or claim a production caller/runtime.

## 8. Revision 2 ownership recheck — 2026-10-12

- D8: current `src/sigforge` bounded search still finds no production caller of `evaluate_production_execution_eligibility()`/`current_production_execution_eligibility()`; `trade_service.py` does not reference the module. The wiring deliverable is assigned to `DEV-12` (`G-08` producer); it is unimplemented and owner approval is pending (`HD-04` integration boundary, `HD-15` runtime scope).
- Paper persisted-ID: `trade_service.py:465-477` dispatches live/testnet to the canonical persisted-ID path; the paper/candidate branch still calls `StrategyIntentResolver` (`:612-614,650`). The convergence deliverable is assigned to `DEV-11` (`G-09` producer, `SP-A3`); it is not implemented; no mode exception is registered.
- G-20 verifier: no independent authoritative fill-source verifier found in bounded search; `economic_lifecycle.py:199-204` only labels `REAL_FILL_SOURCE_KIND` on constructor input, and `tests/test_economic_feedback_store.py:27-41` confirms enum/`source_kind` divergence in fixtures. Verifier implementation and independent tests are assigned to `DEV-16`; contract/authority decisions remain `HD-10`. `G-20`/`G-12` remain blocked.
- Phase F: `docs/governance/2026-09-sigforge-development-roadmap.md:212-225` orders Phase F after Phase E, while `docs/system-knowledge/41-research-to-production-boundary.md:23-28` requires persisted canonical Decision + D8 for production execution, and canonical production activation is only enabled after Phase H/I (`G-19` → `G-07`). No superseding decision artifact exists. Revision 2 registers the resolution mechanism requirements under `HD-15a/b/c` and in `G-17`; `G-17` and Phase-F mainnet execution remain blocked.
- No tests were run in Revision 2; this section records ownership assignment in planning documents only, not implementation.

## 9. Revision 3 record — 2026-10-12

### R3-1 (G-18 decision contract)

- Original evidence: Gate registry closability row `G-18` required a human decision whose owner/artifact contract was registered nowhere; `G-18` appeared in the HD register only as an HD-15 downstream mention and an HD-18 prohibition clause.
- Disposition: `HD-18` (Phase H Handoff approval) covers a different decision, so a new main entry `HD-19` was added (Phase G production-qualification decision contract: approver, process, readable artifact schema, grant/refuse + revocation semantics, prerequisites `G-04`+`G-17`, downstream `G-19`/`G-07`/`G-08`). Main HD count 18→19; `HUMAN_DECISION` 4→5; `MIXED` unchanged at 14. Registration is planning completeness, not human approval; owner remains `UNKNOWN` and `G-18` remains BLOCKED.
- Anchors: human-decision-register.md header/复算/HD-19 row/决策顺序 5; milestone-and-gate-registry.md `G-18` row + closability row; dependency-graph.md mermaid `HD19` edge + text; master-roadmap.md Phase G crosswalk row; README.md statistics + Revision 3 note.

### R3-2 (HD-04 / DEV-12 approval scope)

- Original evidence: DEV-12 hooked the D8 integration-boundary approval to `HD-04`, but the registered HD-04 question covered only the `contracts -> layer7_evolution` Governance BLOCK edge; the broader "architecture boundary owner" label existed only in dependency-graph.md:30 (used by DEV-24).
- Disposition: kept the main HD count stable; added sub-items `HD-04a` (governance BLOCK edge, original scope) and `HD-04b` (D8 execution-admission integration boundary, including unresolved predicate-authority assignments). `HD-04b` is a pending human decision, not an approval; DEV-12 now references `HD-04b`; the dependency-graph label was updated to `HD-04a/b`. DEV-24's existing HD-04 reference is unchanged and gains no new authority.
- Anchors: human-decision-register.md HD-04 row; development-node-registry.md DEV-12 Required human decisions; dependency-graph.md HD04 label.

### R3-3 (D8 predicate → authority mapping)

- Source verification (read-only) for all eight predicates; the binding mapping table is in milestone-and-gate-registry.md ("D8 predicate → authority mapping"). Confirmed authorities: `verify_production_execution_authorization` (authorization), `current_readiness_verdict` (readiness derivation), C06 `StrategyDecisionToTradeIntentAdapter` (provenance + intent), Pipeline RiskGuard `proposal.risk_passed` (risk), `PendingApproval`+`production_auto_confirm_forbidden` (HITL), `evaluate_cross_state_invariants` (invariants; two snapshot entry points share one evaluator).
- UNKNOWN items recorded (not guessed): (1) `venue_valid` has no single authoritative producer in bounded search — candidates (venue_gate order filter, readiness `venue_*` fields, DEV-14 evidence) are not a readiness authority; stays fail-closed False pending `HD-04b`. (2) `current_readiness_verdict()` returns an all-False default state today (`small_live_readiness.py:74`); the real `SmallLiveReadinessState` composer is unimplemented/unconfirmed. (3) invariant snapshot entry point (app vs pipeline) is a wiring engineering decision under `HD-04b`, not a second authority.
- The evaluator's input booleans are not fact authorities; verdict derivation (`production_execution_eligibility.py:82-99`) is not an authority. No source code was modified; Frozen Zone untouched.

### Round facts

- Files modified: human-decision-register.md, milestone-and-gate-registry.md, development-node-registry.md, dependency-graph.md, README.md, master-roadmap.md, evidence-and-audit-reconciliation.md, coverage-and-review-report.md (8 files; baseline-worktree-manifest.md untouched).
- Statistics recomputed from entries: 25 DEV (statuses 3/11/6/4/1), 9 MS, 21 Gates, 19 HD (5 HUMAN_DECISION / 14 MIXED / 0 EXTERNAL_CONDITION / 0 UNKNOWN), primary sprints SP-00=2/SP-A1=5/SP-A2=3/SP-A3=3/SP-A4=2/SP-B1=2/SP-UI1=1/UNSCHEDULED=7; sub-items now include `HD-04a/b` in addition to `HD-06a..e`, `HD-15a..c`.
- Invariants maintained: `HD-19`/`HD-04b` OPEN with owner UNKNOWN; `G-18` BLOCKED; Phase F blocked until `HD-15c` artifact; `G-20`→`G-12` and `G-08`/`G-09` closure conditions unchanged; Phase E/F/G/H/I order unchanged; status remains `DRAFT — NOT APPROVED FOR EXECUTION`.
- No tests run; no research/collection/inference/service/testnet/venue/trading action. Git baseline at revision time: HEAD `139eef6ea6acc46680540503c587b11ab99b99c9`, `master`, 36 tracked dirty / 271 untracked / 0 staged; the 9 roadmap files are pre-existing untracked files edited in place; baseline manifest untouched. Independent acceptance of Revision 3 has NOT been performed.

## 10. Revision 3 independent acceptance — 2026-10-12

- A1 baseline: HEAD `139eef6ea6acc46680540503c587b11ab99b99c9` / `master` / 36 tracked dirty / 271 untracked / 0 staged re-verified before acceptance; the 10 roadmap files are pre-existing untracked files; baseline manifest untouched.
- A2 (HD-19/G-18): HD-19 (Phase G production-qualification decision contract) confirmed distinct from HD-18 (Phase H handoff approval); owner/artifact fields OPEN/UNKNOWN; registration recorded as planning completeness, not approval; G-18 closure evidence is the readable qualification-decision artifact bound to scope/time/signer after `G-04`+`G-17`; E→F→G→H→I dependencies self-consistent.
- A3 (HD-04 boundary): finding — the original `HD-04b` merged three decisions with different approval responsibilities (D8 integration boundary; `venue_valid` unique authority; readiness-state composer). Disposition (B1, evidence-unique): split into `HD-04b` (integration boundary + verdict consumption point + invariant snapshot entry), `HD-04c` (`venue_valid` authority), `HD-04d` (readiness composer). Sub-item count changes only; main HD count stays 19; all three remain OPEN/UNKNOWN. Historical Revision 3 records above describe the pre-split state and are superseded in current references by this split.
- A4 (D8 predicates): all eight mapping rows re-verified against current source (`production_execution_eligibility.py:55/82/102/120/132`; `small_live_readiness.py:74` default-False state; `cross_state_invariant.py:63/106/196`; `production_execution_authorization_verifier.py:81`; `pipeline.py:60`; `trade_service.py:416/861`; `venue_gate.py:20`). Confirmed: readiness has no real state composer today; `venue_valid` has no provable unique authority; invariants have one evaluator with two snapshot entry points (not duplicate computation); risk/HITL consume auditable pipeline/approval verdicts; evaluator booleans are not fact authorities. No test execution.
- A5 statistics: 25 DEV / 9 MS / 21 Gate / 19 HD (5 HUMAN_DECISION + 14 MIXED) / primary sprints 2/5/3/3/2/2/1/7 — recomputed from entries; cross-references consistent after the B1 split.
- A6 conclusion: `ACCEPTED_FOR_APPROVAL_PREPARATION` (after the B1 split and re-audit). Open human decisions (HD-15a/b/c, HD-18, HD-19, HD-04b/c/d, plus sprint-scope authorizations) are carried into the approval package as blocking decisions, not resolved.
- Approval credential search (bounded): no `ROADMAP_APPROVAL_STATUS`/`APPROVER_IDENTITY`/signed roadmap-approval artifact found in `docs/governance`, `docs/adr`, or the roadmap directory; approval status is `PENDING_HUMAN_AUTHORIZATION`.

## 11. Consolidation-round audit convergence — 2026-10-12

- Inputs: approval-package independent audit result `APPROVAL_PACKAGE_AUDIT_PASS_WITH_OPEN_DECISIONS` with one hard cross-reference error, 12 HDs without PAD entries, and file-change-count discrepancies in the consolidation delivery report.
- A1: matrix SP-B2 row cross-link corrected — `HD-10` now references `PAD-18`（未决）, not PAD-06 (PAD-06 = `HD-04c`); `HD-11`（`PAD-19`） added to SP-B2 prerequisites; SP-A3/SP-B3/SP-UI1/SP-MODEL1 所需审批 cells updated to PAD-15/16/17, PAD-20/21/22, PAD-23, PAD-24.
- A2: `PAD-13..PAD-24` added for HD-03/05/07/08/09/10/11/12/13/14/16/17; all approvers UNKNOWN; register now has 24 PAD rows plus the Phase B authority model (seven independent decision-power classes; no default single approver).
- A3: historical counts annotated (271 untracked etc. are package-generation-time values; approvals must bind the actually measured baseline at signing); PAD-11 prerequisite updated; correct file-change record established by mtime evidence — consolidation round modified 7 files (human-decision-register, development-node-registry, milestone-and-gate-registry, dependency-graph, evidence-and-audit-reconciliation, coverage-and-review-report, README) and created 4 approval files; the earlier report's "9 modified"/"8 modified" statements were incorrect (sprint-sequencing untouched at 10:31:39, master-roadmap last written 11:21:15 in Revision 3 round).
- Phase D: sprint authorization status register added to the matrix — all 10 sprints `NOT_AUTHORIZED`; state changes require the corresponding PAD decision.
- Phase E: unified decision packet created (`human-decision-packet.md`, D-01..D-33). Phase F (recording formal decisions) was NOT executed: no human decision or credentials were received in this round; status remains `PENDING_HUMAN_AUTHORIZATION`.
- No tests run; no research/collection/inference/service/testnet/venue/trading action.
