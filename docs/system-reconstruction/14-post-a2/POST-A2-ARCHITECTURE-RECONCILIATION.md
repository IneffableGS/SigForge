# Post-A2 Architecture Reconciliation

> **Type:** read-only architecture reconciliation. No code, test, governance,
> contract, threshold or identity change; the only artefact is this report.
> **Baseline:** `master` @ `8585326`, 2026-09-30. Frozen Zone ZERO-DIFF.
> **Purpose:** establish the true post-A2 frontier and select the next minimal,
> legitimate Vertical Slice — not to make Qualification `QUALIFIED`.

---

## 1. Executive Summary

1. A2 is real: the approved Directional Return Claim contract is implemented
   (two additive claim-plane edits + one adapter + 28 tests) and produced a
   **real** `ClaimVerdict` from real Binance historical data, consumed by the
   **existing** Qualification producer. `LONG = NOT_CLAIMED`, `SHORT = FALSIFIED`.
2. `Qualification = NOT_QUALIFIED` is **not** a defect. It is the honest
   conjunction of (a) a real claim that failed its criterion / was falsified,
   (b) `R1`/`R2` criteria that are `NOT_RUN` because they are **DEFERRED**, and
   (c) a multiplicity criterion that is `NOT_RUN` because nothing produces the
   `VERIFIED` status.
3. **The mainline cannot advance past Qualification on engineering alone.** Two
   of the four qualification criteria (`robustness`, `replication`) are blocked by
   *missing Human semantics*, not by missing code.
4. Candidate / EvidencePackage / Certification are additionally blocked by
   three concrete, independently verifiable facts (see sections 8–10):
   `form_candidate` requires `QUALIFIED`; the H03 evidence identity carries
   `production_hypothesis_id = "no-production-counterpart"`; and the package
   producer requires `evidence.evidence_gate_passed` (the 22 bps bar).
5. **Recommended next slice:** `A2-CLOSURE` — persist the directional claim's
   result into the canonical stores and run the **existing** certification-path
   orchestration to record the exact stop-point. It is engineering-only,
   governance-ready and reuses existing producers. `R1`/`R2` remain a **separate
   Human decision** and were not touched.

## 2. Current Baseline

| Item | Value |
|---|---|
| Branch / HEAD | `master` / `8585326` |
| A2 commits | `4d0ec44` (contract materialized + approved), `8585326` (implementation) |
| Later commits | none |
| Frozen Zone | **ZERO-DIFF** |
| Working tree | pre-existing user WIP only (12 tracked + untracked set); untouched |
| A2 runtime evidence | `data/foundation_runs/vs02b-h03/directional_claim/{evaluation_contract.json,evaluation.db,multiplicity.json,long/*,short/*}` |

## 3. Code Truth vs Document Truth vs Artifact Truth

| Claim about the system | Code truth | Document truth | Artifact truth | Verdict |
|---|---|---|---|---|
| `DIRECTIONAL_RETURN` is a supported claim type | `VALID_CLAIM_TYPES` includes it; `evaluate_claim` dispatches it | contract 2.1 approved | real verdicts produced | **CONSISTENT** |
| Directional evidence binds run/evidence/sequence/direction | enforced fail-closed in `ClaimSubmission.__post_init__` + exact-match loader | contract 2.1 | measurement artifacts carry all six binding fields | **CONSISTENT** |
| IC claim path unchanged | only an additive dispatch line was added | contract 2.1 "IC semantics unchanged" | claim regression suites pass | **CONSISTENT** |
| Claim to Qualification is the only path | `build_qualification_result` is the only producer; no alternate | contract 3 | real `claim/qualification.json` written by the adapter | **CONSISTENT** |
| `R1`/`R2` unresolved | no criterion definition exists in code or governance | contract 2.9 `DEFERRED` | `criterion_results.robustness/replication = NOT_RUN` | **CONSISTENT** |
| A2 approval decision matrix | — | `A2-DIRECTIONAL-CLAIM-APPROVAL.md` section 4 still shows `HUMAN` rows that later contract decisions superseded | — | **DOC DRIFT (minor)** |
| Knowledge-layer freshness | HEAD is `8585326` | `docs/system-knowledge/*` headers still cite `6068a87` | — | **DOC DRIFT (navigation only)** |

## 4. Current Canonical Mainline

Statuses: `REAL/VERIFIED` · `PARTIAL` · `CONTRACT ONLY` · `BLOCKED` ·
`DEFERRED` · `NOT IMPLEMENTED` · `NOT AUTHORIZED`.

| Layer | Status | Evidence |
|---|---|---|
| DatasetIdentity | `REAL/VERIFIED` | byte identity re-verified on the run dataset |
| ReplayManifest | `REAL/VERIFIED` | `replay_manifest.json` in the run root |
| ResearchRun (and sequence) | `REAL/VERIFIED` | `50ce0726…`, sequence `6a2f8908…` |
| AlphaEvidence / EvidenceIdentityV1 | `REAL/VERIFIED` | `RESEARCH_OOS_EDGE`, horizon 6, trace-bound |
| Criterion artifacts | `PARTIAL` | run-defined `oos/robustness/replication/multiplicity`; verified by existence + sha256 only |
| **Directional Claim** | **`REAL/VERIFIED`** | real `ClaimVerdict` per direction (A2) |
| IC Claim | `PARTIAL` | path intact; blocked on a real 10-symbol/4h panel for positive results |
| Qualification | `REAL/VERIFIED (NOT_QUALIFIED)` | `build_qualification_result` output; see section 6 |
| Candidate | `BLOCKED` | requires `QUALIFIED`; see section 8 |
| EvidencePackage | `BLOCKED` | requires `evidence_gate_passed`; see section 9 |
| CertificationDecision | `BLOCKED` | requires a candidate-bound package + economic binding; see section 10 |
| Production Strategy Authority | `NOT AUTHORIZED` | no active grant; human-only |
| StrategyDecision / D7 / TradeIntent | `PARTIAL` (offline/mocked per VS-01A/B) | 29 pre-existing failures in that plane |
| C06 / C07 / C08 / OMS / Binance | `NOT AUTHORIZED` | no live order; Frozen Zone untouched |
| ExecutionTruth / EconomicSample | `NOT IMPLEMENTED (by design)` | zero fills implies `NOT_AVAILABLE` |
| Evaluation / Evolution | `PARTIAL` | generic OUTCOME wiring; no canonical feedback edge |

## 5. A2 Verified State

```text
Research      dataset bytes re-verified; run + sequence + evidence identity resolved
Directional   claim_type DIRECTIONAL_RETURN; direction ±1; run_id/evidence_id/sequence
              deterministic, fail-closed, exact-match (no latest/timestamp/fuzzy)
IC path       unchanged (additive dispatch only); claim regression suites pass
Qualification only build_qualification_result; no alternate or app-side fake
Real result   LONG  n=497 edge -3.9335 -> NOT_CLAIMED
              SHORT n=447 edge -27.5737 ci_high -17.5624 -> FALSIFIED
Cross-check   LONG net edge reproduces the canonical run's net_edge_bps = -3.933
```

## 6. Qualification Blocker Analysis (why `NOT_QUALIFIED`)

| Criterion / input | Status | Producer | Validator | Artifact | Governance owner | Closed? | Deferred? | Truly needed now? |
|---|---|---|---|---|---|---|---|---|
| `oos` | **PASS** | directional measurement | `build_qualification_result` (sha256 only) | `long/measurement.json` | A2 contract | **CLOSED** | no | already satisfied |
| `robustness` (R1) | `NOT_RUN` | **none** | — | none | **Human (undefined)** | **NO** | **DEFERRED** | no — needs a Human definition first |
| `replication` (R2) | `NOT_RUN` | **none** | — | none | **Human (undefined)** | **NO** | **DEFERRED** | no — needs a Human definition first |
| `multiplicity` | `NOT_RUN` | `evaluate_multiplicity` (DECLARED) | `holm_step_down` | `multiplicity.json` | RG-05/RG-06 + P5-A/M1-A | method closed; `VERIFIED` never produced | no | **yes, as engineering** |
| `claim_status` | `NOT_CLAIMED` / `FALSIFIED` | directional evaluator | recomputed on read | `verdict.json` | A2 contract | CLOSED | no | real result — not a blocker |
| `research_unit_lock_sha256` | present but **not a real LOCK** | run carries the NO-UNIT-LOCK doc hash | — | `no_unit_lock.json` | **Human (H03 identity)** | **NO** | no | no — H03 identity decision pending |
| `EconomicBinding` | `NOT_AVAILABLE` | — | — | — | execution plane | n/a | n/a | **no** (zero fills) |

So `NOT_QUALIFIED` is the honest conjunction of a real negative result, two
undefined criteria, and one unwired status. **Nothing here is a bug to patch.**

## 7. R1 / R2 Semantic Status

Strictly distinguishing *governance semantics undefined* from *code defined but
producer missing*:

```text
R1 robustness   : governance semantics UNDEFINED (object / input population /
                  statistic / subgroups / pass condition never decided).
                  The only artefact, criterion/robustness.json, is run-defined,
                  LONG-only, same-dataset, 22 bps-internal, hash-verified only.
                  => PRIMARY GAP = missing Human semantic decision (SEMANTIC DEBT).
                  A producer cannot be written without inventing the criterion.

R2 replication  : governance semantics UNDEFINED (what counts as an independent
                  segment / dataset separation / replication identity /
                  acceptance criterion). cycle-agreement-v1 is same-dataset
                  thirds; h_xsec_4h_replication.py is research-only, AUTHORITY=NONE.
                  => PRIMARY GAP = missing Human semantic decision (SEMANTIC DEBT).

Common to both  : an engineering producer/validator/orchestration is ALSO missing,
                  but it is secondary — writing it now would fabricate semantics.
```

**STOP respected:** neither R1 nor R2 was implemented and no placeholder was
created. `build_qualification_result` therefore reports them `NOT_RUN`
(fail-closed), which is the correct behaviour.

## 8. Candidate Boundary

`form_candidate` (the single canonical producer,
`application/candidate_formation.py`) requires, fail-closed:

```text
1. qualification_result persisted in a QualificationResultStore and canonical
2. verify_qualification_result(...) ok
3. qualification_status == "QUALIFIED"                    <-- hard
4. strategy_definition.source_hypothesis_ref == qualification.hypothesis_ref
5. evidence_identity.research_unit_ref == qualification.research_unit_ref
6. evidence_identity.production_hypothesis_id == qualification.hypothesis_ref  <-- hard
7. exactly ONE evidence_ref equal to evidence_identity_fingerprint
```

| Question | Answer |
|---|---|
| Sole producer? | `form_candidate` (no second producer, no bypass path) |
| Does the current qualification output satisfy it? | No |
| Does it need `QUALIFIED`? | **Yes** — hard precondition (line 3) |
| Can it consume `NOT_QUALIFIED`? | **No** (`QUALIFICATION_RESULT_NOT_QUALIFIED`) |
| Legacy candidate producer? | none on the canonical path |
| Real blockers today | (a) `QUALIFIED` unreachable (R1/R2 + multiplicity); (b) the A2 adapter writes `qualification.json` as a file, **not** into `QualificationResultStore`; (c) H03's mapping record and evidence identity carry `production_hypothesis_id = "no-production-counterpart"` which is not `H03` ⇒ `EVIDENCE_HYPOTHESIS_MISMATCH`; (d) no canonical H03 `StrategyDefinition` bound to the hypothesis |

## 9. EvidencePackage Boundary

`build_evidence_package_from_alpha_evidence` requires, before anything else:

```text
evidence is not None
evidence.evidence_gate_passed is TRUE      <-- equals (ci_low >= 22.0 bps)
a non-empty validation_trace_id
```

| Sub-question | Answer |
|---|---|
| Candidate to EvidencePackage identity/lineage/compatibility | already modelled (candidate_id, research_run_id, hypothesis_id, dataset fingerprint, qualification/evaluation/claim refs, mechanically derived integrity criteria) |
| Real blocker for the A2 evidence | `evidence_gate_passed = FALSE` (directional `ci_low_bps = -25.94`, far below 22 bps) so the producer returns `None` |
| `EconomicBinding = NOT_AVAILABLE` — expected or a gap? | **Expected fail-closed** (zero fills). The DEC-CERTAUTH section 10 binding is a *precondition* of the certification entry and needs bound ledger + economic-sample substrate; there is nothing to bind. It is **not** a producer capability gap to be "fixed" by synthesis. |

## 10. Certification Boundary

`evaluate_certification` needs: a sealed package fingerprint; `candidate_id` /
`research_run_id` / `hypothesis_id`; a **verified** `qualification_result_ref`
(otherwise the qualification-backed criteria are forced `NOT_RUN` and the
decision is `NOT_CERTIFIED`); a **verified** economic evidence type
(`DIRECTIONAL_TRADE_EDGE`, HG-04); and, at the authority entry
`evaluate_evidence_package`, the P0-6 canonical economic binding as a
**precondition** (failure returns `INVALID` and the criteria are never evaluated).

| Question | Answer |
|---|---|
| Needs `QUALIFIED`? | not directly — it needs a *verifiable* qualification ref, which in practice means yes |
| Needs a Candidate? | **Yes** — `candidate_id` is required |
| Needs an EvidencePackage? | **Yes** — the entry takes a sealed package |
| Needs EconomicBinding? | **Yes** — precondition at the authority entry |
| Closed conditions | thresholds `ci_low >= 22` / `n >= 50` / `net > 0`, evidence-type gate, NOT_RUN enforcement, package/integrity mechanics |
| Deferred/absent | economic binding substrate (no fills); upstream candidate/package |
| Why `NOT_RUN` | there is **no Candidate and no Package** (Certification was never entered) — not a criterion FAIL. `NOT_RUN` is not `FAIL`. |

## 11. Economic Boundary

```text
Research Plane  net_edge_bps (-3.9335 / -27.5737)  is not  Execution Plane realized net_bps
EconomicBinding = NOT_AVAILABLE     Real Orders = ZERO
```

This is the normal research/execution boundary. No `EconomicSample`, fill, or
`17 bps as realized cost` substitution was used anywhere, and none will be.

## 12. Legacy Isolation

```text
legacy families  analyze / trade / workflow / paper / shadow / freqtrade / legacy adapters
import edges from the canonical research-claim-qualification path: NONE
  claim_plane_adapter documents "No legacy trade/serve/workflow imports"
  directional_claim, candidate_formation, qualification_result_producer and
  claim_verdict import no legacy module
```

No legacy claim/qualification/candidate producer is reachable from the canonical
pipeline. Disposition: **KEEP / DOCUMENT** (no cleanup performed).

## 13. Architecture Frontier

| Layer | Current State | Canonical Producer | Blocker | Governance Decision Needed? | Next Action |
|---|---|---|---|---|---|
| Dataset | REAL/VERIFIED | L1 dataset builders | none | no | — |
| ReplayManifest | REAL/VERIFIED | L1 replay builder | none | no | — |
| ResearchRun | REAL/VERIFIED | `build_canonical_research_run` | none | no | — |
| Evidence | REAL/VERIFIED | `build_directional_evidence` / `build_evidence` | none | no | — |
| Criterion | PARTIAL | `build_criterion_artifacts` (run-defined) | robustness/replication undefined | **yes (R1/R2)** | await Human definition |
| Directional Claim | **PASS** | `application/directional_claim.py` + claim plane | none | no | maintain |
| Qualification | **NOT_QUALIFIED** | `build_qualification_result` | R1/R2 + multiplicity `VERIFIED` | **yes (R1/R2)** | see section 15 |
| Candidate | NOT_CREATED | `form_candidate` | needs QUALIFIED; store; production_hypothesis_id; StrategyDefinition | **yes (identity)** | blocked |
| EvidencePackage | NOT_CREATED | `build_evidence_package_from_alpha_evidence` | needs Candidate + `evidence_gate_passed` | no (code) | blocked upstream |
| Certification | NOT_RUN | `evaluate_evidence_package` | needs package + economic binding | no (code) | blocked upstream |
| Authority | NOT AUTHORIZED | `production_strategy_authority` | human grant only | **yes** | — |
| StrategyDecision | PARTIAL | `production_strategy_decision` | pre-existing plane failures | no | not this slice |
| TradeIntent | PARTIAL | `strategy_decision_to_intent` | offline only | no | not this slice |
| Execution | NOT AUTHORIZED | C06/C07/C08 | — | **yes** | — |
| ExecutionTruth | NOT IMPLEMENTED | — | no real fills | yes | — |
| EconomicSample | NOT IMPLEMENTED | `economic_lifecycle` | no real fills | yes | — |

## 14. Semantic Debt vs Engineering Debt

**A — Semantic / Governance debt (cannot be solved by writing code):**

```text
A1  R1 robustness criterion undefined                      -> Human decision
A2  R2 replication criterion undefined                     -> Human decision
A3  H03 Research Unit Admission / LOCK / canonical identity (v1 vs v1b) -> Human decision
A4  H03 production-hypothesis counterpart
    ("no-production-counterpart" is deliberate, but nothing defines a real one)
    -> Human decision (identity semantics)
A5  Whether a multi-direction unit's correction can ever be "VERIFIED"
    (what independent verification means)                   -> Human decision if stricter than a recompute
A6  Production authority / real execution truth             -> Human, far frontier
```

**B — Engineering debt (potentially the next slice):**

```text
B1  A2 outputs are file-only: the directional QualificationResult is not written
    into QualificationResultStore, so downstream store lookups cannot see it
B2  No canonical H03 StrategyDefinition bound to the hypothesis (needed by
    form_candidate once QUALIFIED exists)
B3  The multiplicity criterion has no producer that emits VERIFIED
B4  The directional measurement artifact is not the criterion artifact the
    downstream package expects (the package needs evidence_gate_passed anyway)
B5  Pre-existing failures in the production/execution plane (VS-01C/D, C06, D7):
    29 failures, verified identical with HEAD's files — real engineering debt in
    a different slice, out of scope here
```

## 15. Candidate Next Vertical Slices

**Candidate A — `R1+R2 DEFINITION PACK` (semantic preparation, read-only)**

```text
why now        : it is the true blocker of every promotion step
why not now    : it is not implementation; it needs a Human decision, and section 7
                 forbids Codex from inventing robustness/replication semantics
missing        : the Human definitions themselves
Human decision : YES (primary)
Frozen Zone / execution spine : untouched
```

**Candidate B — `MULTIPLICITY VERIFIED PRODUCER`**

```text
why now        : the multiplicity criterion is structurally unreachable for any
                 multi-direction unit (m>=2 implies correction required, and
                 nothing emits VERIFIED)
why not now    : "what counts as independent verification" is a governance
                 question (A5); writing it now risks fabricating semantics, and it
                 unlocks nothing until R1/R2 exist
Human decision : likely YES
```

**Candidate C — `A2-CLOSURE: canonical store persistence + certification-path stop-point`**

```text
why now        : A2 is approved and implemented; the very next canonical consumer
                 (form_candidate) looks the QualificationResult up in
                 QualificationResultStore, and the existing
                 canonical_certification_path orchestration already knows how to
                 stop honestly. Wiring it turns the A2 output into a
                 store-verifiable chain and proves the exact stop-point.
why not now    : nothing — it needs no new semantics, identity, gate or threshold
missing        : store wiring + a stage record (engineering only)
Human decision : NO
Frozen Zone / execution spine : untouched
```

## 16. Recommended Next Slice

```text
NEXT SLICE = A2-CLOSURE
             (Directional Claim to canonical stores to the existing certification
              path, stopping honestly at its true frontier)
```

| Field | Value |
|---|---|
| **Goal** | Turn the approved and coded directional claim result into a **store-verifiable** chain: persist the directional `QualificationResult` (both directions) into the canonical `QualificationResultStore`, wire the existing `canonical_certification_path` orchestration, and record the exact, honest stop-point. |
| **Why now** | `Qualification to Candidate` is the next mainline edge and `form_candidate` requires a store-resident, verifiable `QualificationResult` (`qualification_store.find_by_id`). This is pure engineering on already-closed semantics, and it makes the real frontier machine-visible instead of prose-only. |
| **Inputs** | the real run root `data/foundation_runs/vs02b-h03` and the directional measurement/verdict/submission artifacts already produced by A2 |
| **Existing producers** | `QualificationResultStore`, `canonical_certification_path`, `form_candidate`, `build_evidence_package_from_alpha_evidence`, `evaluate_evidence_package`, `qualification_result_producer` |
| **Required implementation** | a thin adapter in `src/sigforge/application/` (store persistence + stage record) plus focused tests. No change to claim, qualification or certification semantics. |
| **Expected output** | two stored `QualificationResult`s (`NOT_QUALIFIED`) plus a stage record showing `QUALIFICATION_RESULT_NOT_QUALIFIED` implies `Candidate = NOT_CREATED`, and — as a read-only diagnostic — the precise next blocker (`EVIDENCE_HYPOTHESIS_MISMATCH` / package `evidence_gate_passed`) |
| **Tests** | store round-trip and verifier acceptance; honest stop (no fabricated Candidate/Package/Decision); no legacy import edge; Frozen Zone untouched |
| **Governance dependency** | none for the slice itself; `R1`/`R2` remain a **separate Human decision** required before anything at or above `QUALIFIED` |
| **Forbidden changes** | R1/R2 implementation; any threshold (22/17/50/200x3); identity or namespace; Certification/D7/C06-C08/OMS; economic synthesis; Frozen Zone |
| **STOP conditions** | if the wiring needs a new identity, a new Human Gate, a semantic decision, or a threshold change, STOP and report |

## 17. STOP Conditions Checked

```text
code / test / governance / contract / threshold changes by this phase   NONE
new identity / new Human Gate                                          NONE
economic synthesis / fills / 17 bps as realized cost                    NONE
real or demo order                                                      NONE
execution-spine change (A2 touches none of D7/C06/C07/C08/OMS)          NONE
Frozen Zone diff                                                        NONE
R1 / R2 implemented instead of defined                                  NONE (explicitly refused)
A2 regression blamed on pre-existing failures                           verified identical (28 pass; 11/19 and 18/111 match at HEAD)
```

Two pre-existing failure groups were re-verified as unrelated to A2:
`test_t2_replay_and_run_from_real_data` (`ENTRY_ADMISSION_INELIGIBLE:PROVIDER_UNKNOWN`,
reproduced with no claim code in the path) and 29 execution-plane failures
(identical with HEAD's versions of the two A2-modified files).

## 18. Final Baseline

```text
A2 Contract Approval   = APPROVED
Implementation Ready   = YES
Directional Claim      = PASS (real-data verified)
Claim Verdict          = LONG NOT_CLAIMED / SHORT FALSIFIED
Qualification          = NOT_QUALIFIED (oos PASS; robustness/replication/multiplicity NOT_RUN)
Candidate              = NOT_CREATED
EvidencePackage        = NOT_CREATED
Certification          = NOT_RUN
EconomicBinding        = NOT_AVAILABLE
Real Orders            = ZERO
REAL_TRADING_ELIGIBLE  = FALSE
Frozen Zone            = ZERO-DIFF

R1 = DEFERRED (semantic)      R2 = DEFERRED (semantic)
NEXT SLICE = A2-CLOSURE       (not implemented in this phase)

Recommended, not performed: refresh the Master Context frontier and the A2
approval decision matrix (documentation drift only), per this report.
```
