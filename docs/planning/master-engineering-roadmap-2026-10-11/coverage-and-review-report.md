# Coverage and Review Report

> 初版完整性复核快照：2026-10-11；当前适用结论见本文 Revision 1 addendum（2026-10-12）。文档仍是DRAFT规划产物，不是源码审计全面完成声明或实现授权。

## 1. 主线覆盖 crosswalk

旧全周期审计 `END-TO-END-MATRIX.md` 的 22 个节点映射到唯一开发节点：

| 旧矩阵节点 | Master node | 覆盖 / 关键边 |
|---|---|---|
| N01 ResearchIntent / Unit | DEV-01 | 新输入与授权，不将H03拒绝外推 |
| N02 Requirement / Admission / Lock | DEV-01 | exact requirement/lock binding |
| N03 Source / Dataset | DEV-02 | source/time/manifest/bytes |
| N04 Replay / Measurement | DEV-03 | 同身份重放与measurement |
| N05 PIT / Regime / Closed Candle | DEV-02 | causal timestamp/gap/bar closure |
| N06 Evidence Identity | DEV-04 | evidence/run/package identity |
| N07 Qualification | DEV-05 | verdict honest propagation |
| N08 Candidate | DEV-06 | qualified-only construction |
| N09 Certification | DEV-07 | exact package/cert binding |
| N10 Production Authority | DEV-08 | human grant/lifecycle |
| N11 StrategyDecision | DEV-09/10 | authoritative context + canonical producer caller |
| N12 TradeIntent / C06 | DEV-11 | persisted Decision ID consumer |
| N13 Policy/Risk/HITL/C07 | DEV-12 | no-bypass authorization |
| N14 OMS | DEV-13 | isolated simulation E2E |
| N15 Venue / Binance | DEV-14 | explicit environment gate |
| N16 Execution Truth | DEV-15 | reconciliation/recovery |
| N17 EconomicSample | DEV-16/17 | actual fill + full content snapshot |
| N18 Evaluation/Evolution | DEV-18/19 | finding identity and accountable owner |
| N19 ResearchIntent feedback | DEV-20/21 | human release + explicit mapping + canonical entry |
| N20 API/UI | DEV-22 | canonical read model/auth |
| N21 CI/dependency/Governance | DEV-00 | reproducibility and boundary recovery |
| N22 Audit/recovery/security | DEV-24 | cross-cutting observability/no-repeat |

Thus every listed historical node is covered; coverage does not mean its source or runtime behavior has been reverified. The approved A/B split is represented by separate A nodes and B persistence/release nodes.

## 2. Duplicate-planning / architecture review

- **Reuse, do not clone:** canonical `StrategyDecision` producer, active registry, `StrategyDecisionStore`, `FoundationProvenanceResolver`, C06 adapter, C07/C08/Pipeline/OMS and existing EconomicSample contract remain target components.
- **No second scheduler/outbox:** current feedback SQLite store is WIP only; do not rebrand it as dispatch/outbox. Research release returns only through the owner-approved canonical research entry.
- **No second identity:** feedback `sample_snapshot_fingerprint` is explicitly a content snapshot of the existing EconomicSample, not a replacement for `economic_sample_id`; no numeric-equality joins.
- **No duplicate TradeService path by assumption:** API ID pass-through and live/testnet resolver already exist in source. The paper-mode StrategyIntentResolver path is separately recorded for owner/scope reconciliation.
- **No broad cleanup:** legacy Evaluation/Reflection paths, optimizer, research history and dirty source are not declared redundant based on naming or audit warnings.

## 3. Dependency / gate / status review

- Registry node IDs `DEV-00..DEV-24` are unique; each has one primary milestone, explicit dependencies/downstream, a gate, acceptance/exit condition, evidence, sprint mapping, risk and authorization condition.
- Milestones `MS-00..MS-08` each have entry and exit conditions and linked gates. The initial draft Gate set `G-00..G-16` has been extended in Revision 1 to `G-00..G-20`; current counts and phase ordering are in the addendum below.
- Capability preparation and production activation are separate acyclic partial orders. Feedback returns only to `ResearchIntent[n+1]` after explicit human release; otherwise it terminates at pending/rejected status.
- Current statistics are derived from unique registry IDs/status and primary `UNSCHEDULED` mapping: 25 nodes, 9 milestones, 21 gates, 18 human-decision/external-condition entries, 3 blocked nodes and 7 unscheduled primary nodes. DEV-18/19 supporting membership does not duplicate nodes.
- Statuses keep `PARTIAL`, `IMPLEMENTED_NOT_RUN`, `BLOCKED`, `HUMAN_DECISION_REQUIRED`, `DEFERRED` separate. No node is declared complete.

## 4. Current first blockers and safe parallel work

- **Engineering:** current remote CI status after the 2026-10-10 audit is `UNKNOWN`; audited same-SHA CI/Governance failures are `AUDIT_REPORTED`, not a new result. WIP ownership remains unknown.
- **Research:** no current approved non-protected input/run verified; H03 request remains scoped blocked, not globally prohibitive.
- **Strategy orchestration:** provider/as-of/scope and composition owner missing; canonical producer has no production caller. It must not connect to default trade execution yet. D8 evaluator likewise has no production execution caller in bounded source search; mainnet confirmation is a separate startup gate.
- **Feedback:** WIP typed persistence is structurally present but unexecuted and has no production caller; G-20 authoritative fill verifier, Evaluation owner, reviewer auth, target mapping and scheduler decision remain open.
- **Safe parallel candidates after their own scope approval:** CI root-cause isolation; A offline Research vertical after HD-06; B isolated synthetic persistence tests; read-only UI auth/DTO design. Venue/model/research side effects stay gated.

## 5. UNKNOWN / insufficiently inspected

1. Newer GitHub CI/Governance runs, if any, after the 2026-10-10 audit snapshot.
2. Original raw execution records behind historical A `114 passed` / B `62 passed`; they were not found in the bounded planning/audit/reconstruction/governance document search.
3. Whether earlier `test_t8_full_canonical_decision` was renamed, removed or belonged to another checkout. Current test search found `test_t8_unbound_research_evidence_not_persisted` in untracked WIP only; no test was run.
4. Current clean-HEAD full Research→Certification→Authority runtime; production canonical Decision producer call path; current exact market/risk input sources.
5. Effective D7/venue/HITL readiness, actual fills, fill-source verifier, production EconomicSample, feedback reviewer/target/scheduler owners.
6. Current candidate-model license applicability, service price/limits, data privacy, or any SigForge model performance/runtime. External-reference facts remain dated snapshots.
7. WIP authorship/approval for all 36 tracked dirty and 261 untracked baseline paths.

## 6. Safety and change-boundary review

- Both existing audit directories and all listed files remain unchanged; no history rewrite or research output was produced.
- Frozen Zone path groups from `docs/system-knowledge/32-system-invariants.md` showed no Git-visible tracked/untracked entries at baseline; ignored files are outside this statement.
- `.venv` and `.env` were not accessed. No tests, build, lint, service, model inference, data acquisition, research, venue, testnet or transaction ran.
- No staging, commit or push. Only new files are expected under this date-stamped directory; original worktree manifest remains separately preserved.
- Global `git diff --check` baseline already returned exit 2 for preexisting `AGENTS.md:199` blank line at EOF, with CRLF replacement warnings; it was not “fixed” by rewriting WIP.

## 7. Initial draft packaging validation — 2026-10-11 (historical baseline)

- Directory contains the 9 requested roadmap deliverables plus `baseline-worktree-manifest.md` = **10 new files**. Node headings count to 25 unique IDs; milestone rows 9; Gate rows 17; decision rows 17; each node has a Gate/Sprint/parallelization field; N01–N22 crosswalk rows count to 22.
- Registry status recomputation: **3 BLOCKED**, **4 HUMAN_DECISION_REQUIRED**, **7 UNSCHEDULED**. Current primary mapping list is `DEV-14/15/16/19/20/21/23`.
- Internal relative Markdown links: **0 broken**. New Markdown trailing whitespace scan: **0 lines**. The registry dependency edge set topologically visited **25/25** nodes in the final Kahn sort; the explicit `ResearchIntent[n+1]` return edge is excluded from same-generation ordering and remains human-gated.
- Baseline comparison: **PASS** — all 297 pre-existing `git status --porcelain=v1 --untracked-files=all` entries match the manifest after excluding this directory. Final status: branch `master`, HEAD unchanged, 36 tracked dirty, 271 untracked (261 original + 10 new), staged 0. Frozen Zone Git-visible entries: 0.
- Final global `git diff --check`: **exit 2**, same pre-existing `AGENTS.md:199: new blank line at EOF`; CRLF replacement warnings across pre-existing dirty files. No original dirty file was rewritten to clear it. `git diff --check` omits untracked docs, so they were checked by the separate whitespace scanner above.
- No unit/integration tests were run (planning-only request). No research, collection, model inference, service, testnet, venue or transaction action occurred.
## 8. Revision 1 correction / current validation basis — 2026-10-12

This addendum supersedes only the initial draft's planning counts/sequence where corrected; it does not rewrite baseline evidence or claim source implementation.

### MRR findings

| Finding | Revision 1 disposition | Current gate/source status |
|---|---|---|
| MRR-001 D8 / `--confirm-live` | `G-08` now requires the real execution caller to consume fail-closed D8 before OMS; `G-10/G-17` separately require mainnet `--confirm-live` and pilot authorization/evidence. Evaluator existence and CLI parameter flow are not closure evidence. | `G-08/G-17 BLOCKED`; startup flag source wiring exists; D8 production caller and live runtime evidence not found. |
| MRR-002 adopted Phase E/F/G/H/I order | Crosswalked E=`MS-02/G-04`, F=`MS-05/G-17`, G=`MS-05/G-18`, H=`MS-03/G-19`, I=`MS-03/G-07`→`MS-04/G-08`. No formal superseding decision found in the bounded governance/post-A2/audit search; A/B direction is not a supersession. | F caller's compatibility with document 41 canonical Decision/D8 preconditions remains `BLOCKED/UNKNOWN`; no silent stage reorder. |
| MRR-003 paper/simulation ID path | `G-09`, DEV-11 and SP-A4 now require persisted-ID pass-through, invalid/missing rejection before OMS/venue, and testing the approved target path rather than legacy-only path. | Current `TradeService` paper/candidate branch still uses `StrategyIntentResolver`; planning requirement only, no code changed. |
| MRR-004 synthetic vs real fill | Added separate `G-20` authoritative fill-source verifier prerequisite to `G-12`; SP-B1 remains synthetic-only and cannot close either real-fill gate or release/scheduler authorization. | Fixture contains `source_kind=test-only` despite the enum provenance; no actual fill-source verifier/current fill evidence verified. |
| MRR-005 unscheduled count | Sprint heading corrected to seven unique primary-unscheduled DEV nodes. | 7; see node registry. |
| MRR-006 primary/support milestones | All 25 DEV rows explicitly state `primary_milestone_id` and `supporting_milestone_ids`; DEV-18 primary MS-07/support MS-06; DEV-19 primary MS-06/support MS-07. | 25 unique nodes, no double count. |
| MRR-007 A/B partial order | SP-B1 now has only its own HD-01 WIP-scope + isolated temporary-store prerequisites; no dependency on SP-A1 completion. | Parallel capability preparation does not close production gates. |
| MRR-008 decision/external classification | Added mutually exclusive type to each HD. Added HD-18 because adopted Phase H names a distinct Handoff approval but the original 17-item register had no approver/record-contract decision. | 18 total: 4 HUMAN_DECISION, 0 EXTERNAL_CONDITION-only, 14 MIXED, 0 UNKNOWN. Owner remains UNKNOWN. |

### Current registry recomputation and evidence limits

- DEV: 25 unique IDs (`DEV-00..24`); statuses: BLOCKED=3, PARTIAL=11, IMPLEMENTED_NOT_RUN=6, HUMAN_DECISION_REQUIRED=4, DEFERRED=1. Primary milestone counts sum to 25 (MS-00=2, MS-01=5, MS-02=3, MS-03=3, MS-04=2, MS-05=2, MS-06=3, MS-07=3, MS-08=2). Primary Sprint counts: SP-00=2, SP-A1=5, SP-A2=3, SP-A3=3, SP-A4=2, SP-B1=2, SP-UI1=1, UNSCHEDULED=7. Candidate scopes in the sprint table do not override these primary assignments.
- Milestone: 9 (`MS-00..08`). Gate: 21 (`G-00..20`). HD: 18 (`HD-01..18`); pure external-only count is 0, while 14 MIXED entries contain both human and objective external prerequisites.
- Phase F/G/H/I production activation cannot be considered ready from the stage crosswalk alone. D8 caller is not found; `serve-trading --confirm-live` flow is source-visible but not runtime-verified; `G-17` remains blocked by the unproved Phase-F path.
- The source, test-source, test-execution, production-caller and real-environment evidence levels remain separate. This documentation revision runs no tests and does not promote historical A `114 passed` / B `62 passed` reports.
- Initial `baseline-worktree-manifest.md` is unchanged. Current Git recheck: `master`, HEAD `139eef6ea6acc46680540503c587b11ab99b99c9`, 36 tracked dirty, 271 untracked including these 10 planning files, 0 staged.

## 9. Revision 2 addendum — 2026-10-12

- P1-1 (D8 caller ownership): assigned to `DEV-12` as an explicit deliverable (`G-08` producer, `SP-A4`); evaluator/test existence still does not close `G-08`; owner pending `HD-04`/`HD-15`. No new DEV node needed.
- P1-2 (Phase F resolution mechanism): requirements for a formal superseding/exception decision artifact registered under `HD-15a/b/c` and in `G-17`; the conflict stays unresolved and blocking; no stage reorder and no invented exception.
- P1-3 (G-20 verifier ownership): assigned to `DEV-16` (implementation + independent tests); contract/authority decisions remain `HD-10`; `G-20` closes only on verifier evidence plus separately approved real-fill proof; `G-12` stays blocked until then.
- P2-2 (paper persisted-ID convergence): assigned to `DEV-11` within `SP-A3` (`G-09` verifying gate); the legacy `StrategyIntentResolver` branch remains an explicitly recorded non-compliant remainder until convergence is implemented and tested.
- HD-06/HD-15: split into explicit independently closable sub-items (`HD-06a..e`, `HD-15a..c`); whole IDs close only when all sub-items close; no classification churn and no fabricated `EXTERNAL_CONDITION` entries.
- Gate-to-Evidence closability table added to `milestone-and-gate-registry.md` for `G-08/09/10/17/18/19/20`; evidence levels remain mutually non-substitutable.
- Counts unchanged and recomputed: 25 DEV (BLOCKED 3 / PARTIAL 11 / IMPLEMENTED_NOT_RUN 6 / HUMAN_DECISION_REQUIRED 4 / DEFERRED 1), 9 MS, 21 Gate, 18 HD (4 HUMAN_DECISION / 14 MIXED / 0 EXTERNAL_CONDITION / 0 UNKNOWN), primary sprints SP-00=2, SP-A1=5, SP-A2=3, SP-A3=3, SP-A4=2, SP-B1=2, SP-UI1=1, UNSCHEDULED=7.
- Status remains `DRAFT — NOT APPROVED FOR EXECUTION`; no Sprint is approved or started; no production/trading eligibility is implied.

## 10. Revision 3 addendum — 2026-10-12

- R3-1: `HD-19` added for the Phase G production-qualification decision contract (distinct from `HD-18`); main HD entries 18→19 (`HUMAN_DECISION` 4→5, `MIXED` 14, `EXTERNAL_CONDITION`/`UNKNOWN` 0). `G-18` stays BLOCKED; owner `UNKNOWN`; registration ≠ approval.
- R3-2: `HD-04` split into `HD-04a` (governance BLOCK edge, original scope) and `HD-04b` (D8 execution-admission integration boundary + unresolved predicate-authority assignments, pending human decision); DEV-12 now references `HD-04b`; main HD count unchanged by this split.
- R3-3: D8 predicate→authority mapping table added to the Gate registry from current-source verification. Unknowns recorded: `venue_valid` authority (fail-closed until `HD-04b`), `SmallLiveReadinessState` composer (readiness currently derives all-False), invariant snapshot entry point (engineering decision under `HD-04b`).
- Counts recomputed from entries after Revision 3: 25 DEV (BLOCKED 3 / PARTIAL 11 / IMPLEMENTED_NOT_RUN 6 / HUMAN_DECISION_REQUIRED 4 / DEFERRED 1), 9 MS, 21 Gate, 19 HD (5 / 14 / 0 / 0), primary sprints SP-00=2, SP-A1=5, SP-A2=3, SP-A3=3, SP-A4=2, SP-B1=2, SP-UI1=1, UNSCHEDULED=7.
- The Revision 2 addendum above records Revision 2's 18-HD snapshot and is superseded only in current counts by this section; no history was rewritten.
- Status remains `DRAFT — NOT APPROVED FOR EXECUTION`; no Sprint started; no production/trading eligibility implied; no tests run; independent acceptance not performed.

## 11. Revision 3 acceptance record — 2026-10-12

- Independent acceptance result: `ACCEPTED_FOR_APPROVAL_PREPARATION` after one controlled B1 fix and re-audit; no rejection findings and no regression introduced by Revision 3.
- B1 fix: `HD-04b` split into `HD-04b` (D8 integration boundary), `HD-04c` (`venue_valid` authority), `HD-04d` (readiness composer) because approval responsibilities differ; main HD count unchanged (19); sub-items are OPEN/UNKNOWN and not approvals.
- The Revision 3 addendum (section 10) records the pre-split `HD-04a/b` state; current references use `HD-04a..d` (see human-decision-register, DEV-12, dependency-graph, and the Gate-registry D8 mapping).
- Statistics after acceptance (recomputed): 25 DEV / 9 MS / 21 Gate / 19 HD (5 HUMAN_DECISION + 14 MIXED + 0 + 0) / primary sprints SP-00=2, SP-A1=5, SP-A2=3, SP-A3=3, SP-A4=2, SP-B1=2, SP-UI1=1, UNSCHEDULED=7.
- Approval package prepared in this directory: `approval-brief.md`, `approval-decision-register.md`, `execution-scope-authorization-matrix.md`, `human-approval-record-template.md`. No signed approval credential exists; status `PENDING_HUMAN_AUTHORIZATION`.
- Invariants maintained: `DRAFT — NOT APPROVED FOR EXECUTION`; Phase E/F/G/H/I order; G-17/G-18/G-19/G-07/G-08/G-09/G-20/G-12 closure conditions unchanged; no Sprint started; no stage/commit/push; no tests run.

## 12. Governance convergence record — 2026-10-12

- Audit convergence: SP-B2 cross-reference fixed (HD-10 → PAD-18, no longer PAD-06); PAD-13..24 added (register total 24); authority model added (seven decision-power classes, no default single approver); historical counts annotated; unified decision packet `human-decision-packet.md` (D-01..D-33) created; sprint authorization register added — all 10 sprints `NOT_AUTHORIZED`.
- File-change record corrected by mtime evidence: consolidation round = 7 modified + 4 created (not 9/8 as earlier reported).
- No formal decision received; roadmap remains `DRAFT — NOT APPROVED FOR EXECUTION`, approval status `PENDING_HUMAN_AUTHORIZATION`; Gates unchanged; no Sprint started; no tests run.
