# SIGFORGE — ARCH-RESET FINAL ADVERSARIAL FACT AUDIT (PHASE 9)

Method: Phase 2–4 conclusions treated as CLAIMS. Every item below re-verified
independently from source (file:line), machine-readable artifacts, runtime
scheduler state, governance checks, and the test suite executed in this
session. No automatic fixes were applied.

## Attack-vector re-verification

**(a) NO CERTIFIED CANDIDATE → Strategy TradeIntent?**
FAIL-CLOSED — PROVEN. Source: `strategy_intent_resolver.py:64-67` (`if not candidate.certified: return None`; provenance verdict required); `trade_service.py:394-404` (candidate authorization not READY → return before any resolver call). Runtime: `tests/test_reality_semantics.py::test_b_uncertified_candidate_never_produces_alpha_intent`, `tests/test_strategy_intent_resolver.py::test_uncertified_candidate_fails_closed`, `tests/test_analyze_service.py::test_trade_service_l1_l5_blocks_without_certified_candidate` (re-ran green this session).

**(b) UNCERTIFIED / STALE / MISMATCHED certification → ExecutionPipeline?**
PARTIAL.
Uncertified / mismatched / tampered: FAIL-CLOSED — PROVEN. `certification_provenance.py:50-90`: artifact must exist in DecisionStore, fingerprint recomputed and matched, evidence_fingerprint matched, decision == CERTIFIED. Tests: `test_certification_provenance.py` (missing ref / missing artifact / fingerprint mismatch / evidence mismatch / tampered / NOT_CERTIFIED / not-marked-certified) — all green.
STALE: **NOT ENFORCED** — the verifier has no timestamp/expiry check (`decision_timestamp_utc` is unused at runtime); certification lifetime is an OPEN governance item (DEC-CERTAUTH-2026-09-16 §7/§10). Currently UNREACHABLE (no CERTIFIED artifact exists anywhere: only `docs/audits/2026-08-27-h-xsec-official-evidence/certification_decision.json` = NOT_CERTIFIED), but the gap is real. **PROPOSED CHANGE / HUMAN GATE (not implemented): expiry/re-certification evaluation before binding.**

**(c) STALE last_proposal executed?**
FAIL-CLOSED — PROVEN (post-Phase 3). Source: `trade_service.py:625-646` — the proposal is accepted only after the trade's own publish, and only when `intent_handler.last_intent.intent_id == intent.intent_id`; otherwise `PROPOSAL_INTENT_MISMATCH` fail-closed with no order. Runtime: `tests/test_strategy_trade_intent_wiring.py::test_strategy_trade_intent_mismatch_fails_closed` (green). Residual fact: if a bus callback throws, InProcessBus logs-and-continues → last_proposal stays stale → the identity guard rejects it (fail-closed behavior verified by construction of the guard).

**(d) L4 advisory intent → production execution path?**
CONTRADICTION RESOLVED FOR THE TRADE MAINLINE; NON-BLOCKING RISK REMAINS ELSEWHERE.
Trade mainline: no L4 publish possible (`publish_trade_intent=False`, factory.py:1754 guard) — PROVEN by test.
Non-trade analyze with execution: L4 publish still possible in non-live modes (factory default `publish_trade_intent=True`); OPEN intents always create PendingApproval and NEVER auto-execute inside `propose` (approval_policy.py:78-100 — paper included); CLOSE/REDUCE auto-execute inside propose when `approval_expired_v0` ON + `auto_close_reduce` True (designed risk-reduction); live-mode publication is fail-closed via `run_alpha_gate` (decision_pipeline.py:586-605). CLASSIFICATION: DOCUMENTED RISK / PROPOSED CHANGE (advisory-only channel) — not a certified-strategy bypass; no path to live.

**(e) L7 → execution?**
BLOCKED / NOT PRESENT — PROVEN. Exhaustive scan of `layer7_evolution/**`: zero imports of ExecutionPipeline / propose / exchange / OMS. Only edge is the one-way persistence projection L5→L7 (`native_projection.py`, alpha_bps hardcoded 0.0).

**(f) Research → execution?**
NOT PRESENT — PROVEN. `layer3_research`, `research_advisory`, `layer7_evolution`, `experiments` contain no order-placement calls; the only `research_advisory` execution contact is the PAPER-only HITL channel (`cli/research_advisory.py:178-184` — "only paper mode is enabled in Phase-1"; `advisory_paper.py` builds a FakeExchange paper pipeline). No research module can reach a live exchange.

**(g) Second execution seam?**
NOT FOUND — PROVEN. Exhaustive scan: order placement exists only under `layer5_execution/exchange/*` (binance.py, fake.py); `governance/checks/security_boundary.py` ENFORCES at runtime that `.create_order/.create_entry_order/.execute_intent` calls outside `src/sigforge/layer5_execution` are BLOCK findings (current run: PASS, 0 findings). Sole spine entries: `ExecutionPipeline.propose` / `confirm_and_execute` (pipeline.py:1085/1234, internal `_execute_via_policy_spine`:910). All propose/confirm callers inventoried: execution_handler (sanctioned bus subscriber), trade_service (post-candidate-gate), pilot harness (HITL), experiment live_driver (guarded), research-advisory paper CLI, backtest/simulation (backtest-only, StrategyPort gated OFF by default), ops/demo scripts (demo profile).

**(h) Provenance mismatch fail-closed?**
PROVEN (see (b) mismatch cases + Phase 2 intent-identity fields). The TradeIntent carries `strategy_source.candidate_id / certification_id / certification_decision_fingerprint / evidence_id` (intent_adapter.py), and the trade mainline binds the executed proposal to the intent by id.

**(i) Wrong candidate / wrong strategy version?**
PARTIAL — GAP FOUND (no fix applied). FACT: `verify_certification_provenance` does NOT compare `candidate.strategy_id` against `decision.candidate_id` (certification_provenance.py:63-89) — a candidate object labeled with a different strategy_id but carrying a decision's exact refs/fingerprints would pass. Concrete evidence: the test fixtures themselves bind `strategy_id="s1"` to a decision issued for `candidate_id="cand-1"` and pass (certauth_helpers.py). `strategy_authority.CertifiedStrategyVersion.matches_candidate` WOULD catch this, but the binding is not wired into the trade path and has no durable registry (Phase 8 §8). Currently UNREACHABLE (no CERTIFIED decision exists). **PROPOSED CHANGE / HUMAN GATE (not implemented): enforce `candidate.strategy_id == decision.candidate_id` in the canonical verifier and/or require an ACTIVE CertifiedStrategyVersion binding in the trade path.**

**(j) Approval / Policy / Risk bypass?**
NOT FOUND — PROVEN. All execution flows through `_execute_via_policy_spine` (Frozen Zone, untouched: `git status` zero diffs under layer5_execution). OPEN intents require PendingApproval in every mode; testnet/live × OPEN never auto-confirm even with settings (approval_policy.py:60-70); live profiles enforced `force_open: false` and `auto_confirm_modes` without "live" (security_boundary.py, PASS). Trade-mainline auto-confirm runs only after candidate gate + provenance + identity checks.

## Cross-cutting fact re-verification

* Certification authority: unique (`evaluate_certification`); single artifact on disk = NOT_CERTIFIED; DecisionStore tamper check active.
* Candidate: NONE (RG-05 v2: 0/18 qualified; RG-06: 0/42 qualified; thresholds 22 bps / n≥50 unchanged — `config_invariant` PASS).
* REAL_TRADING_ELIGIBLE: FALSE, derived only; nothing in this session set or could set it TRUE.
* Frozen Zone: zero modifications this program (git status + `frozen_zone_integrity` unchanged at 144 pre-existing findings).
* Scheduled tasks: full inventory taken (17 unique + 4 duplicate Phase13 rows); no task invokes the trade mainline; Runtime-Watchdog args defect registered (Phase 8 §4/§11).
* Runtime truth: no orders/fills occurred during Phases 2–4/8/9 (tests are paper/fake-exchange; no live/testnet order was issued by this program).
* Governance check (re-run after all changes): `verdict=PENDING exit_code=0`; only pre-existing pending items (P5 continuity chain gap, post-p5 readiness audit) — both fail-closed and pre-dating this program.

## FINAL STATUS

~~~text
ARCHITECTURE STATUS          PROVEN (Option A contract + wiring; sole seam; fail-closed)
CERTIFICATION STATUS         COMPLETE BUT NO QUALIFIED CANDIDATE (NOT_CERTIFIED only artifact; NOT RUN for new rounds)
PRODUCTION STATUS            REAL_TRADING_ELIGIBLE = FALSE (fail-closed, derived)
STRATEGY-DRIVEN LIVE STATUS  NOT PROVEN (no certified candidate; path wired + guarded, never exercised live)
TRUTH STATUS                 NO NEW TRUTH CLAIMS (no orders in this program; pre-existing P5 continuity gap remains FAIL_CLOSED/pending)
PROVENANCE STATUS            PROVEN for intent→decision→certification reverse chain; PARTIAL for stale-certification and wrong-candidate-id gaps (registered, Human Gate)
FROZEN ZONE STATUS           INTACT (0 modifications)
REGRESSION STATUS            GREEN (48 + 22 + 37 + 71 + 2 targeted tests; governance checks unchanged)
~~~

### Findings ledger

| # | Finding | Class | Disposition |
|---|---|---|---|
| 1 | Stale certification not expired at runtime | PARTIAL | PROPOSED CHANGE / HUMAN GATE (DEC-CERTAUTH open item) |
| 2 | Verifier does not bind candidate.strategy_id == decision.candidate_id | PARTIAL (gap) | PROPOSED CHANGE / HUMAN GATE |
| 3 | No durable Production Strategy Registry; binding in-memory only | PARTIAL | PROPOSED CHANGE / HUMAN GATE |
| 4 | Non-trade analyze L4 publish in non-live modes (CLOSE/REDUCE may auto-execute inside propose) | DOCUMENTED RISK | PROPOSED CHANGE / HUMAN GATE |
| 5 | Orchestrator publish boundary is a wiring assumption, not a gate | NON-BLOCKING | DOCUMENTED |
| 6 | Runtime-Watchdog scheduled-task Arguments contain doubled path | DEFECT (monitoring) | PROPOSED CHANGE / HUMAN GATE |
| 7 | IntentSource lacks CERTIFIED_STRATEGY identity for Option A intents | NAMING GAP | PROPOSED CHANGE / HUMAN GATE |
| 8 | hourly_research_cycle has no production caller | ORPHAN | DOCUMENTED |
| 9 | Phase13-Accumulate scheduled task duplicated (×4 rows) | HYGIENE | DOCUMENTED |
| 10 | P5 continuity chain gap (pre-existing, fail-closed) | UNKNOWN/OPEN | pre-existing, pending Human-approved day-0 chain |

### Verdict vocabulary

~~~text
PROVEN        Option A contract + trade-mainline wiring; sole execution seam; fail-closed gates (a,c,d-trade,g,h,j)
PARTIAL       Provenance plane (stale + candidate-id binding gaps, items 1-3)
MISSING       Durable production strategy registry; certification expiry enforcement
BYPASS        NONE FOUND (attack vectors a-j re-verified from source + runtime checks)
UNKNOWN       Writer of fresh soak_demo heartbeat; P5 continuity day-0 chain (pre-existing)
CONTRADICTION NONE (Phase 1 claims #6/#10 were CONFIRMED as real defects and resolved for the trade mainline in Phase 3)

STRATEGY-DRIVEN LIVE ROUTE = NOT PROVEN
  (wired, fail-closed, and auditable — but with CERTIFIED_CANDIDATE = NONE the route
   has no authorized candidate and has never executed a strategy-driven live order.)
~~~

STOP = TRUE — awaiting Human Decision. No commit, no push, no RG-09, no cleanup.
