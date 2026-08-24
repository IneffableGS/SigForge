# Final Architecture & Codebase Closure Audit

- Date: 2026-08-24 (Asia/Shanghai)
- Baseline: `master` @ `8efbc86` (= `origin/master`)
- Scope: read-only architecture / codebase closure audit; no production-code change
- Method: repository facts + CodeGraph call graph + Vulture + Ruff + Semgrep +
  jscpd + manual reference verification; Superpowers verification discipline
  (evidence-before-claims).

## 1. Executive Summary

SigForge is a gated multi-agent crypto alpha operating system organised as a
four-plane architecture (Control / Cognition / Policy / Execution / Evolution /
Cross-cutting) over an L0-L7 layer stack, with a contract spine
(MarketSnapshot -> ResearchEvidence -> Prediction -> AlphaAssessment ->
SignalBundle -> TradeIntent -> PolicyVerdict -> OrderCommand -> Order/Fill/Position
-> Outcome -> EvolutionUpdate) and a Frozen Zone (Execution Truth / OMS Contract /
Risk Gate / Safety State Machine / Fill-Outcome chain).

The first live Mainnet round-trip (P4 mainnet200) is COMPLETE and independently
evidence-backed: entry (0.06 SOL), STOP + TAKE-PROFIT protection live-verified,
sanctioned reduce-only exit, final flat proven by venue + OMS + reconciliation.
R3 is formally COMPLETED-NO-CANDIDATE; CERTIFIED_CANDIDATE = NONE;
REAL_TRADING_ELIGIBLE = FALSE; P5 is waiting on real time (168h).

Since the prior Phase 1/2 discovery (baseline `8f93593`), a first
simplification wave has already been executed and verified: six proven-dead
symbols (D001-D003, D005-D007) and four dead config fields (D008) are removed,
the legacy M2 example config is gone, `factory.py` was split (1,993 -> 1,660
lines) and `cli/admin.py` was split (4,460 -> 1,416 lines). The current HEAD is
materially cleaner than the discovery baseline.

This audit finds no FIX_REQUIRED defect. The remaining findings are
non-blocking simplification/removal candidates concentrated in (a) three
parallel notification stacks, (b) ~10 globally-unused `_v0/_v1` execution
feature flags plus two non-v0 dormant flags, (c) a handful of Frozen-Zone
methods with no callers, (d) SQLite `row_factory` template duplication, and
(e) cosmetic lint (unused imports / annotation-only `Any` / import ordering).
None of these are correctness, safety, contract, reconciliation, or
auditability violations. They are engineering polish, not engineering backlog.

## 2. Current Architecture

### 2.1 Repository map (current, measured)

| Area | Contents | Role |
| --- | --- | --- |
| `src/sigforge/contracts` | contract spine types | cross-cutting truth |
| `src/sigforge/core` | config/secrets/events/event_bus/exchange/observability | infrastructure |
| `src/sigforge/layer0_universe` .. `layer4_decision` | universe/data/factor/forecast/research/scenario/council | cognition |
| `src/sigforge/layer5_execution` | risk/portfolio/approval/oms/safety/truth/recovery/exchange/bridge/fallback/submission | policy + execution (Frozen) |
| `src/sigforge/layer6_memory`, `layer7_evolution` | memory + evolution/governance | cognition + evolution |
| `src/sigforge/application` | factory/services/trade/strategy_engine | control (assembly + entry) |
| `src/sigforge/api`, `cli`, `tui`, `ui`, `workflow`, `runtime` | entry + orchestration | control |
| `src/sigforge/pilot` | manual/HITL mainnet pilot harness | isolated execution-test path |
| `src/sigforge/persistence`, `audit`, `notifications`, `plugins` | storage/audit/notify/plugin host | cross-cutting |

Measured size: 788 `.py` files, ~4.25 MB source; CodeGraph index 1,632 files /
23,714 nodes / 67,414 edges (index up to date).

### 2.2 Authority model (verified, no duplicated authority)

- Hard Sizing Truth = `PortfolioEngine` (L5 Policy). L4/L7 portfolio advisories
  are soft recommendations only (ADR-0304). Verified: single sizing authority.
- OMS truth = `OrderManagementSystem` (orders/fills/positions).
- Venue truth = Binance adapter (live position/order/fill).
- Submission truth = `IntentSubmissionLedger` (single-flight claim).
- Final-flat truth = `reconcile_execution` (positions + orders + fills).
- Approval authority = `ApprovalManager` (atomic confirm, replay-safe).
- Safety authority = `SafetyStateMachine` + `KillSwitch` + `EmergencyFlatten`.

### 2.3 Dependency direction

Dependencies flow cognition -> policy -> execution -> venue; evolution observes
but never orders (ADR-0303/0306); control (CLI/API) may only orchestrate, never
bypass policy. No reverse coupling that re-opens a closed boundary was found in
the execution path.

## 3. Real Mainnet Execution Path

Traced from the actual pilot harness docstring and verified against source:

```text
Human CLI (sig-forge pilot request --phase mainnet200 --consent-real)
  -> PilotHarness -> TradeIntent(IntentSource.HUMAN)
  -> ExecutionPipeline.propose
       run_protector -> RiskGuard.pre -> ApprovalManager.create_pending (HITL)
  -> (human) sig-forge pilot confirm --consent-real
  -> ExecutionPipeline.confirm_and_execute
       run_protector -> ApprovalManager.confirm (atomic, replay-safe)
       -> RiskGuard pre + PositionSizer + RiskGuard post
  -> _route_execution
       IntentSubmissionLedger.claim (single-flight) -> mark_submitting
       -> OMS.execute_intent -> BinanceExchange -> OrderResult
       -> _mark_execution_outcome -> _after_execution -> _record_fill
  -> protection placement (STOP_MARKET + TAKE_PROFIT_MARKET, reduceOnly)
  -> sanctioned reduce-only exit (OMS.execute_reduce_only_close)
  -> reconcile_execution (positions + orders + fills)
  -> submission ledger + decision ledger + evaluation ledger
  -> final flat verified (venue + OMS + reconciliation)
```

Layer count for a real round-trip: request -> approval -> confirm -> intent ->
sizing -> risk -> OMS -> execution -> venue -> protection -> position ->
reduce-only exit -> reconciliation -> ledger -> TCA -> evidence -> final flat.
Each layer has a non-replaceable responsibility: HITL authorization, risk gate,
sizing truth, single-flight, venue adapter, protection-before-position,
reduce-only exit, reconciliation, and evidence immutability are each a distinct
safety/audit boundary. This depth is business-necessary complexity, not code
complexity.

The Mainnet path does not traverse the dormant alternative paths
(`policy_spine_v1`, `use_order_command`, legacy `risk_engine.pre_check`); those
are target-architecture seams kept behind off-by-default flags.

## 4. Dependency / Authority Analysis

| Question | Finding |
| --- | --- |
| Dependency direction reasonable? | Yes (cognition->policy->execution; evolution observe-only). |
| Reverse coupling? | None in the execution path. |
| Modules with multiple responsibilities? | `application/factory.py` (assembly, already split), `cli/admin.py` (command surface, already split), `layer5_execution/pipeline.py` (routing + risk + fill, Frozen). |
| Abstractions that are historical wrappers? | `policy_spine_v1` / `use_order_command` / `risk_engine` alternative paths (target seams / fallback). |
| Modules without real runtime caller? | Frozen-zone dead methods (see section 7), dormant flags (see section 7). |

## 5. Complexity Analysis

Real complexity drivers (not file/LOC counts):

- Concept count: high (alpha hypothesis, scorecard, governance gate, regime,
  sizing truth, candidate, certification, pilot phases). This is the domain
  model, codified in ADRs + CONTEXT.md.
- Authority count: 8 verified authorities, each single-owner. No overlap.
- State transitions: order lifecycle, approval lifecycle, safety state machine,
  submission state machine - each distinct, auditable, with tests.
- Dependency depth: moderate; golden-chain tests document the spine.
- Execution path depth: 16 layers for a live round-trip; each a safety/audit
  boundary.
- Cross-layer coupling: controlled via contracts; no critical breach found.
- Duplicated semantics: notification (3 stacks), dormant flags, SQLite
  `row_factory` template, alternative execution paths.
- Failure modes: fail-closed at every gate (candidate-less live blocked,
  no-default-env, expired approval terminal, single-flight, kill switch).
- Operational complexity: high but explicitly documented (runbooks, recovery,
  reconciliation, soak checklists).

A new senior engineer's real onboarding difficulty is the domain model +
governance semantics (alpha gates, certification, candidate lifecycle) and the
Frozen-Zone safety semantics - both inherent to a gated quant system - not the
code organisation. The code-organisation complexity has already been reduced
once (factory/admin splits); the residual is concentrated in non-runtime seams.

## 6. Duplication Analysis

| Duplication | Evidence | Classification |
| --- | --- | --- |
| Notification: `notifications/feishu*`, `layer5_execution/ops/notifier.py`, `tools/ops/notify.py` | three independent stacks, each with consumers | SIMPLIFY (merge channels abstraction; preserve severity semantics) |
| SQLite `row_factory` template | ~26 modules repeat connection + row_factory | SIMPLIFY (shared helper; no behaviour change) |
| Alternative execution paths | `risk_guard_v0` (live) vs `policy_spine_v1` (dormant) vs legacy `risk_engine` | KEEP (documented capability/fallback) |
| L4 soft risk vs L5 hard risk | intentional (ADR policy planes) | KEEP |

jscpd measured only 99 exact clones / 1,414 duplicated lines (1.32%) across 731
files - a low duplication rate, indicating the large surface is not copy-paste
sprawl.

## 7. Dead / Legacy Analysis

Vulture (`--min-confidence 80` with `vulture_whitelist.py`) reports only test
fixtures and unused locals - no dead production functions. Manual reference
verification (`rg`) against current HEAD:

| Candidate | Status | Runtime caller | Risk | Classification |
| --- | --- | --- | --- | --- |
| D001-D003, D005-D007 (death_ledger_by_measured_regime, patch_artifact_metadata, write_universe, GlobalMacroSource, IsolationReport, get_logger) | REMOVED (verified absent) | n/a | n/a | already done |
| D008 four dead settings fields | REMOVED (verified absent) | n/a | n/a | already done |
| `core/config/binance_env.py::iter_environments` | present, no caller | Frozen Zone | low | REMOVE (await explicit approval) |
| `approval.py::ensure_confirmable` | present, no caller | Frozen Zone | low | REMOVE (await approval) |
| `binance.py::client_order_id_for` | present, no caller | Frozen Zone | low | REMOVE (await approval) |
| `circuit_breaker.py::should_escalate` | present, no caller | Frozen Zone | low | REMOVE (await approval) |
| `safety/store.py::SAFETY_STATE_KEY` | present, no caller | Frozen Zone | low | REMOVE (await approval) |
| `reconciliation.py::SEV3` | present, no caller | Frozen Zone | low | REMOVE (await approval) |
| `repository.py::get_fill_correction` | present, no caller | Frozen Zone | low | REMOVE (await approval) |
| `_v0/_v1` unused flags (see section 13) | present, off | dormant seams | low | SIMPLIFY (only those without activation plan) |
| `workflow/` YAML DAG | experimental side-track (ADR-0009) | cli/workflow only | low | KEEP |
| `bandit/rl/shadow_*` | observe-only (ADR-0303) | wired for observation | low | KEEP |

No dead/legacy code exists on the live Mainnet execution path. All candidates
above are on dormant seams or the Frozen Zone periphery.

## 8. Safety Boundary Analysis

Verified against source (fresh reads) and the prior adversarial fact audit:

| Boundary | Verification |
| --- | --- |
| Fail-closed environment | no default env; demo/testnet never read mainnet key; testnet retired (rc=3) |
| Approval consumption / replay | `ApprovalManager.confirm` atomically single-winner; duplicate/expired -> None |
| Single-flight replay | `IntentSubmissionLedger.claim` -> mark_submitting; duplicate -> SINGLE_FLIGHT |
| HITL authorization | live profile `auto_confirm_modes=[]`, `force_open=False`; per-approval consent |
| Safety Gate / Kill Switch | `TradingSafetyGate` + `KillSwitch` + `SafetyStateMachine` (Frozen) |
| Protection before exit | OMS places STOP + TP (SELL, reduceOnly, positionSide) at entry |
| Reduce-only exit | `OMS.execute_reduce_only_close`; native fallback close-only |
| Venue / OMS / ledger truth | distinct authorities; reconciliation cross-checks |
| Final-flat verification | `reconcile_execution` (positions + orders + fills) |
| Evidence immutability / WORM | fill/outcome chain immutable; REJECTED rows preserved |
| Auditability | decision ledger + submission ledger + audit logger + safety audit events |

The complexity in the execution layer is business/safety-necessary complexity.
None of it should be merged or removed for aesthetic reasons: the safety,
authorization, venue-truth, ledger, reconciliation, and evidence boundaries
must remain distinct.

## 9. Test Architecture Analysis

- Fresh full run (system Python 3.11.9 / pytest 9.0.3): 4,712 passed /
  2 skipped / 3 deselected / 0 failed, in 42m42s. No failures.
- Given baseline (FACT, unchanged): 4,701 passed / 0 failed / 2 skipped. The
  small count delta vs the baseline is an environment artifact (system Python
  carries a slightly different optional-dependency set), not a regression.
- Collection (fresh): 4,713 collected / 3 deselected / 0 collection errors.
- Contract coverage is strong on the Frozen Zone: golden-chain, order-command
  trace, positive/negative chains, approval replay, safety state machine,
  reconciliation, credential isolation, env isolation.
- Implementation-detail tests exist but do not dominate; fixtures/helpers are
  proportionate. No evidence of production wrappers created solely for tests.
- No test is proposed for deletion in this audit (none proven redundant /
  meaningless / without runtime or contract value).

## 10. KEEP

- Entire Frozen Zone: `layer5_execution` (risk/portfolio/approval/oms/safety/
  truth/recovery/exchange/bridge/fallback/submission), `core/config/binance_env.py`,
  `core/secrets`, `application/live_preflight.py`, `config/small_live/`,
  `config/soak_demo/`.
- Contract spine (`contracts/`), decision/submission/evaluation ledgers, audit
  logger, replay/assembler.
- Alternative execution capability (`policy_spine_v1`, `use_order_command`,
  legacy `risk_engine`) - documented target/fallback seams, off by default.
- `workflow/` DAG (experimental side-track), `bandit/rl/shadow_*`
  (observe-only), plugin host, alpha runtime authority seam (P0-B).
- Ops scripts (`scripts/ops/*`, `tools/ops/*`) - operational capability.
- The full test suite.

## 11. SIMPLIFY

| ID | Candidate | Why non-blocking | Recommended action |
| --- | --- | --- | --- |
| S-01 | Three notification stacks | behaviour-preserving channels merge | merge under one channels abstraction; preserve severity semantics |
| S-02 | SQLite `row_factory` duplication (~26 sites) | shared helper extraction | extract helper; no migration |
| S-03 | Dormant `_v0/_v1` flags with no activation plan (portfolio_engine_v0, policy_spine_v1, risk_split_v0, trading_state_v0, strategy_port_v0, use_order_command) | off-by-default, no runtime path | decide timeline; then collapse or delete |
| S-04 | Cosmetic lint (unused imports, annotation-only `Any`, E402 import order, E702 semicolons, unused locals) | no runtime effect (`from __future__ import annotations`) | lint pass; add `Any` to typing import where used |
| S-05 | Vulture-flagged unused locals/variables | cosmetic | cleanup |

## 12. REMOVE

| ID | Candidate | Evidence | Precondition |
| --- | --- | --- | --- |
| R-01 | `core/config/binance_env.py::iter_environments` | no caller; Frozen file | explicit Frozen-zone approval |
| R-02 | `approval.py::ensure_confirmable` | no caller | Frozen-zone approval |
| R-03 | `binance.py::client_order_id_for` | no caller; parity path uses stable_client_order_id | Frozen-zone approval |
| R-04 | `circuit_breaker.py::should_escalate` | no caller | Frozen-zone approval |
| R-05 | `safety/store.py::SAFETY_STATE_KEY` | no caller | Frozen-zone approval |
| R-06 | `reconciliation.py::SEV3` | no caller | Frozen-zone approval |
| R-07 | `repository.py::get_fill_correction` | no caller | Frozen-zone approval |

All R-candidates are Frozen-Zone methods with zero callers. None is removed in
this audit; they are recorded pending explicit user approval because touching
the Frozen Zone requires a separate, sanctioned change (not part of closure).

## 13. FIX_REQUIRED

```text
FIX_REQUIRED = NONE
```

No finding violates correctness, safety, contract, reconciliation,
auditability, or an architecture invariant. The Ruff `F821 Undefined name`
hits are annotation-only (modules use `from __future__ import annotations`,
so names are never evaluated at runtime) - a hygiene issue, not a defect. The
prior confirm self-block bug (`ee04ea3`) is already fixed and regression-tested.

## 14. Final Closure Decision

```text
ARCHITECTURE_STATUS =
  SOUND_WITH_SIMPLIFICATION_CANDIDATES

FIX_REQUIRED =
  NONE

SAFE_TO_FREEZE =
  YES

MAINLINE_CLOSURE =
  READY
```

Rationale:

- No FIX_REQUIRED engineering defect.
- Mainnet round-trip is closed with venue + OMS + reconciliation triple proof.
- Safety / HITL / Protection / Reconciliation / Ledger are intact and fail-closed.
- R3 is formally NO-CANDIDATE; 22bps gate unchanged; no new research wave.
- P5 is a pure external/waiting state (168h real time), not engineering work.
- Forward Ops is stable; Forward FAIL days are preserved.
- No contract / constitution / ADR violation found.

The remaining SIMPLIFY/REMOVE candidates are optional engineering polish. They
do not block freezing, and none of them should be executed as part of closure.
Remaining open items are external condition / waiting state, not an
engineering backlog. Do not create new development tasks from this audit.

## 15. MCP / Skill / Tool Evidence

| Capability | Status | Used |
| --- | --- | --- |
| CodeGraph CLI | installed (1.5.0); index up to date | yes - call graph + blast radius |
| CodeGraph MCP | `.mcp.json` registers `codegraph` (stdio); no live MCP resource servers returned | CLI used instead |
| Vulture | installed | yes - dead-code candidates |
| Ruff | installed | yes - lint/unused surface |
| Semgrep | installed (1.172.0) | yes - `p/security-audit` |
| jscpd | installed | yes - duplication rate |
| pylint / radon / deadcode / pip-audit | not installed | not used (out of scope; do not install) |
| code-review-graph | not available | not used |
| Superpowers `using-superpowers` + `verification-before-completion` | read | applied as audit/evidence discipline |

Semgrep `p/security-audit` findings are confined to non-trading paths:
`dynamic-urllib-use` (scripts/tools/research `l1_providers.py`), `use-defused-xml`
(ops bookticker script), and a sandboxed `eval` in `layer2_factor/mining/gp.py`.
No finding is on the L5 execution path.

## 16. Commands / Evidence Used

```text
git rev-parse HEAD / origin/master            # 8efbc86, in sync
git status --porcelain                        # only docs WIP + untracked docs
git diff --name-only                          # docs/ops/native-soak-incident-log.md only
codegraph status                              # index up to date
codegraph explore "<execution path symbols>"  # call graph + blast radius
vulture src/ tests/ freqtrade/ vulture_whitelist.py --min-confidence 80
ruff check src/ --output-format concise
semgrep scan --config p/security-audit --metrics=off
jscpd src/ --min-tokens 60 --min-lines 8
python -m pytest --collect-only -q           # 4713 collected / 3 deselected / 0 errors
python -m pytest -q -p no:cacheprovider      # 4712 passed / 2 skipped / 3 deselected / 0 failed (42m42s)
rg <dead-symbol> src/                        # manual dead-code verification
```

## Appendix A - Fact / Finding Labelling

- FACT: repository state, HEAD, git status, test baseline, CodeGraph index
  statistics, measured LOC/file counts.
- TOOL FINDING: Vulture/Ruff/Semgrep/jscpd output, CodeGraph callers/blast
  radius, pytest collection count.
- INFERENCE: dependency direction, authority single-ownership, layer necessity.
- HUMAN JUDGMENT: classification of each candidate and the final closure decision.
- RECOMMENDATION: the SIMPLIFY/REMOVE candidate actions (not executed).

## Appendix B - Compliance Statement

This audit did not modify production code, config, contracts, Safety Gate,
HITL, Protection, Reconciliation, Ledger, execution semantics,
REAL_TRADING_ELIGIBLE, CERTIFIED_CANDIDATE, R2/R3/22bps, P5 timing evidence,
first Mainnet round-trip evidence, or Forward WORM/FAIL evidence. No Mainnet
request/approval/confirm/OPEN/EXIT was created. Frozen Zone = 0 diff. User WIP
(`docs/ops/native-soak-incident-log.md` and untracked audit docs) was untouched.
