# RESEARCH CANONICAL ORCHESTRATION — Build Readiness + Implementation Plan

> VERIFIED_AT_HEAD · HEAD `e9a5481` · 2026-09-28 · READ-ONLY investigation + plan (no implementation).

## 1. Build Verdict

```text
READY WITH PREREQUISITE
```

Prerequisite: research-unit (L2) admission producer semantics (Slice B) needs a Human-approved
admission verdict shape before code; all other slices are pure wiring.

## 2. Why This Is The First Build Unit

Right half (Decision→OMS) is WIRED+VERIFIED (VS-01A/B/C) and blocked ONLY on
missing foundation. Left half is IMPLEMENTED but unwired (producers exist,
production callers zero). Claim-panel data scale (10-symbol backfill) is bigger
and data-heavy; admission process is governance-heavy. Research orchestration
(entry→run→measurement→evidence→claim→qualification) unblocks everything
downstream per unit effort. Evidence: codegraph callers (all key producers show
test-only/fixture callers) + VS-02B real run (chain works when hand-wired).

## 3. Current Research Chain

```text
Research Entry(UNKNOWN/procedure) → Dataset GREEN(IMPLEMENTED+VERIFIED)
→ Replay GREEN → Run YELLOW(IMPLEMENTED, hand-wired only, non-canonical entry)
→ Measurement YELLOW(logic wired in VS-02B script only)
→ Evidence YELLOW → Claim YELLOW(VS-02C wired, verdict INSUFFICIENT)
→ Qualification YELLOW → Candidate GREEN(IMPLEMENTED, no real input yet)
→ Certification GREEN(IMPLEMENTED, never really run)
```

## 4. Producer / Consumer Matrix

| Node | Canonical Producer | Consumer | Current Caller | State | Gap |
|---|---|---|---|---|---|
| Dataset | CcxtOHLCVSource/build_dataset_identity | Replay/Run | VS-02B script only | IMPLEMENTED | orchestration |
| ReplayManifest | manifest assembly (inline) | Run | VS-02B script | IMPLEMENTED | orchestration |
| Admission | NONE (contract only) | canonical entry | — | DESIGNED | producer (Slice B) |
| ResearchRun | build_research_run/canonical | Evidence | VS-02B script/tests | IMPLEMENTED | canonical entry wiring |
| Measurement | compute_measured_edge/_edge_stats | Evidence | VS-02B script/tests | IMPLEMENTED | orchestration |
| Evidence | validate_alpha_evidence | Claim/Qual | production_evidence/VS-02B | WIRED (read path) | run-push wiring |
| Claim | evaluate_claim | Qualification | VS-02C adapter/tests/CLI | WIRED (VS-02C) | data scale only |
| Qualification | build_qualification_result | Candidate | VS-02C adapter/tests | WIRED | real QUALIFIED input |
| Candidate | form_candidate | Package | foundation_assembly/tests | IMPLEMENTED | real QUALIFIED |
| Package | build_evidence_package_* | Certification | tests only | IMPLEMENTED | real candidate |
| Certification | evaluate_certification | Authority | tests only | IMPLEMENTED | real package |

No competing producers. No bypass. No new orphans beyond mapped ones.

## 5. Orchestration Gaps (only true blockers)

- G1 Admission producer: no code mints ResearchDataAdmission (contract + validator only).
  Smallest fix: Slice B admission assembler (dataset-truth → verdict → admission object).
- G2 Canonical entry wiring: build_canonical_research_run callable only with admission;
  VS-02B used non-canonical entry (labeled, temporary). Fix = G1 + delegate.
- G3 Measurement→Evidence push wiring: functions exist, no production trigger. Fix = Slice C.
- G4 Claim data scale: 10-symbol 4h panel backfill (ADR-0513 D10). Fix = Slice D/E data work.

## 6. ResearchRun Admission (Current → Intended → Gap → Boundary)

- Current: contract (`research_eligibility.py`) + `validate_canonical_entry` (called only by canonical builder itself).
- Intended: admission object minted from dataset truth + eligibility verdict, consumed by canonical entry.
- Gap: producer missing (human verdict shape prerequisite).
- Boundary: Slice B ONLY assembles from existing types; no new gate/namespace/semantics.

## 7. Measurement → Evidence → Claim → Qualification (real chain)

`compute_measured_edge` → `validate_alpha_evidence` (record) → `EvaluationLedger`
run-scoped rows → `ClaimSubmission` → `evaluate_claim` → verdict →
`build_qualification_result` (+ artifacts sha). Proven real in VS-02B/VS-02C
(INSUFFICIENT honestly). No step bypassed.

## 8. 210 / 10 Boundary Confirmation

Re-verified: 210 absent from layer5_execution + strategy_engine (dual grep);
claim/research-only per ADR-0513; NOT a production prerequisite. Contracts untouched.

## 9. Proposed Major Module: RESEARCH-CANONICAL-ORCHESTRATION

- input: research intent (hypothesis + dataset selector + window)
- output: persisted run-root → QualificationResult (QUALIFIED/INSUFFICIENT honest)
- ownership: Research plane (application layer, new orchestration module only)
- artifacts/provenance: run-root layout (VS-02B pattern); failure: fail-closed, no partial persists
- tests: real-data small-window + determinism + negative + isolation (VS-02B pattern)
- acceptance: §26 chain executes on real data with zero synthetic

## 10. Implementation Slices

- Slice A — Canonical Research Entry (intent → dataset/replay assembly; reuses VS-02B fetch/identity code into canonical module shape).
- Slice B — Admission / Run Binding (admission assembler + canonical entry delegation; needs human verdict-shape prerequisite).
- Slice C — Measurement → Evidence (OOS → AlphaEvidence → EvidenceIdentity push wiring).
- Slice D — Evidence → Claim → Qualification (claim adapter promotion from VS-02C script-shape to canonical path + panel-scale readiness).
- Slice E — End-to-End Research Run (real-data acceptance: run → QualificationResult, CERTIFIED-or-honest).

Per-slice Scope/Files/Ownership/Preconditions/Implementation/Tests/Verification/
Acceptance/Boundary/Checkpoint defined at implementation time (§10 task spec);
proof rule: real-data run + no synthetic + frozen clean + milestone commit.
push = NOT DONE.

## Slice A — Canonical Research Entry (IMPLEMENTED)

- Objective: single canonical route intent -> dataset -> replay -> run.
- Design: `canonical_research_entry(intent)` assembles/validates/binds/delegates;
  domain logic stays in existing producers (identity/manifest/run stores).
- Files: NEW application/canonical_research_entry.py; research_foundation_run.py
  refactored to delegate (no duplication); tests/test_slice_a_canonical_entry.py (11 tests).
- Ownership: Research plane, application layer.
- Call graph (graph-verified): run_foundation -> canonical_research_entry ->
  fetch/persist/build_entry_run -> existing producers. No competing caller.
- Tests: A construction / B invalid fail-closed / C determinism / D no-synthetic
  imports / E no-execution contact / F live 60-bar smoke (11 passed).
- Real-data verification: live smoke (binance-spot-btcusdt-1h, canonical sequence).
- Acceptance AC-1..AC-16: met except AC-5 note (VS-02B script now delegates;
  retained as measurement-half temporary path, labeled).
- Known limitations: admission NOT_BOUND (Slice B); measurement half stays in
  foundation_run until Slice C.
- Admission boundary: no admission object fabricated; no verdict shape defined.
- Commit: see milestone commit for this slice.

## Slice B — Admission / Run Binding (IMPLEMENTED)

- Objective: Requirement -> Eligibility -> Admission -> Canonical ResearchRun.
- Human Gate (pre-approved Q1-Q5): registry-level requirement allowed (B); registry owner declares via existing contract; no expiry/scope; reuse evaluate_eligibility + produce_admission; no per-run human approval.
- Files: config/research/requirements.jsonl (H03 record req-h03-direct-v1, human-reviewed); canonical_research_entry.py (+resolve/assemble/admission wiring); tests/test_slice_b_admission.py (10 tests).
- Ownership: Research plane; single resolver; existing requirement_id namespace.
- Call graph (graph-verified): entry -> resolve_research_requirement -> evaluate_eligibility -> produce_admission -> build_canonical_research_run. Single producer confirmed (AST: one def each).
- Real-data verification: live 120 bars -> ELIGIBLE -> admitted canonical run (binding True, req-h03-direct-v1).
- Synthetic refused: static bars + production record -> INELIGIBLE (no store write).
- Acceptance: 24-item checklist met (conditional preserved, no fallback, no new fields/identity/gate; measurement half stays Slice C).
- Commit: see milestone commit for this slice.

## Slice C — Measurement -> ResearchEvidence (IMPLEMENTED)

- Objective: canonical Measurement -> Evidence orchestration; no new identity.
- Decision: TWO evidence models are complementary, not competing. AlphaEvidence (OOS edge -> certification economics) is this slice; contracts/ResearchEvidence serves economic/validation-run planes whose preconditions (LOCKED unit, REAL_EXCHANGE_FILL) honestly fail closed with zero fills. No STOP-2.
- Files: NEW application/canonical_research_measurement.py (measure_admitted_run: byte re-verify -> read own files -> MA OOS -> existing edge stats -> existing validator -> AlphaEvidence + EvidenceIdentityV1); research_foundation_run.py delegates measurement half (found adopted from worktree, reviewed, verified); tests/test_slice_c_measurement_evidence.py (10 tests).
- Ownership: single orchestrator (AST-verified one definition); statistics and validator reused untouched (plus orchestration-boundary finite-input guard).
- Binding: measurement reads run-owned files post re-verification (no injection path); N/A recorded for measurement_id (absent by contract, not invented).
- Real-data verification: persisted VS-02B run re-measured (944 points, net -3.933, identity bound).
- No certification gating in producer; no claim/qualification smuggling.
- Commit: see milestone commit for this slice.

## M-D — Evidence -> Claim -> Qualification (IMPLEMENTED)

- claim_plane_adapter extended: fetch_panel_bars (10-symbol real fetch),
  assemble_claim_panel (MA-spread factor values, existing schema), run_claim
  accepts prebuilt panel_db + cycle passthrough; single-symbol assembler
  converged into it (M-G, one route).
- Real verdicts come from the untouched plane (INSUFFICIENT/NOT_CLAIMED).
- claim_to_qualification unchanged (existing producer).

## M-E — Qualification -> Candidate -> Package -> Certification (IMPLEMENTED)

- NEW canonical_certification_path.py: qualify_to_candidate (QUALIFIED-only,
  else NO_CANDIDATE record), candidate_to_package (None-safe),
  package_to_certification (existing entry; zero fills -> honest NOT_CERTIFIED path).
- No threshold/semantic/identity changes.

## M-F — End-to-End Real Run (e2e-real-1, VERIFIED)

- 500-bar BTC run (net -8.871, n 214) + 10x600 4h panel, all real.
- claim NOT_CLAIMED/missing_cycle_provenance (no B3C fabrication) ->
  qualification NOT_QUALIFIED (artifacts PASS) -> NO_CANDIDATE ->
  NOT_BUILT -> NOT_RUN. Chain fully executed, verdicts honest.

## M-G — Final Verification

- Single canonical route per stage (convergence done); 210 absent from spine
  (re-grepped); frozen clean; eligibility FALSE; orders ZERO.
