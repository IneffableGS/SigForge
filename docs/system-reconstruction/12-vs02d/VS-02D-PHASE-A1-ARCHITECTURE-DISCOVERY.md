# VS-02D Phase A.1 — Architecture & Semantic Discovery

> **Type:** read-only discovery. ZERO-WRITE outside this file. No source, test,
> contract, governance, threshold or artifact was modified; no commit was made.
> **Baseline:** `master` @ `33b8066` (2026-10-01). Frozen Zone ZERO-DIFF.
> **Purpose:** separate *system facts* from questions that genuinely require a
> Human decision, before D-R1/R2/R3A/R3B/R4 are put to the Human.
> **Rule observed:** no option was selected and no recommendation is given.

---

## 1. Executive Summary

```text
VS-02D-A1 = READY_FOR_HUMAN_DECISION

Human decisions truly required:  D-R1 YES · D-R2 YES · D-R3A YES
                                 D-R3B NO  · D-R4 YES (separate slice)
```

1. **Two of the five decisions shrink.** `D-R3B` ("what does multiplicity PASS
   mean?") is **already uniquely determined** by the qualification producer, its
   tests and the RG-05 governance row: PASS is *correction/accounting verified*,
   not *family-wise rejection*. `holm_reject` is produced into an artifact and
   consumed by nothing in the qualification chain. Asking the Human again would
   be re-litigating a decided item.
2. **D-R4 is not a blocker of this slice.** The qualification producer and its
   verifier require only a *non-empty* `research_unit_lock_sha256`; H03's
   `no_unit_lock.json` hash satisfies that mechanically. A real LOCK is a
   governance/identity act that gates Candidate/Certification meaning, not the
   production of robustness/replication/multiplicity artifacts.
3. **D-R1, D-R2 and D-R3A are not decidable by code** — and for a sharper reason
   than "nothing exists": adopting an already-**adopted** semantic from another
   plane would itself be an inference the governance forbids. The IC claim plane
   has an approved stability criterion (`rolling_ic_stability >= 0.60`) and an
   approved independence notion (`>= 3` non-overlapping OOS cycles), but both
   live on the IC/normalized-IC domain and belong to `ClaimPolicy`; ADR-0514
   explicitly excludes "all" baselines from standing in for cross-regime
   robustness and defers cross-regime to a future XREG ADR. The directional
   bps-return plane has no adopted robustness or replication semantics.
4. **Identity work is not needed.** `DatasetIdentity`, `ReplayManifest`,
   `ResearchRun` and `EvidenceIdentityV1` are all per-instance content-addressed
   types; a second dataset / run / evidence is a new *instance*, not a new
   namespace. No new identity was proposed.
5. **The missing layer differs per criterion**: D-R1 and D-R2 miss *semantics
   first, producer second*; D-R3A misses only the *act* (the method, family and
   p-value source are closed), and an existing verification pattern already
   exists to host it.

---

## 2. Baseline

```text
HEAD            33b8066   branch master
prior slices    VS-01A..D PASS · VS-02A/B INCOMPLETE · VS-02C PASS · VS-02D Phase A/B BLOCKED
real run        data/foundation_runs/vs02c-h03-foundation/ (1000 closed 1h bars, 14 usable events per direction)
criterion state oos PASS · robustness NOT_RUN · replication NOT_RUN · multiplicity NOT_RUN
claim           LONG CLAIMED / SHORT NOT_CLAIMED   qualification NOT_QUALIFIED (both)
read-only ops   git log/-S history scans, repo-wide greps, artifact reads, 6 existing test files (117 passed)
writes          this file only
Frozen Zone     ZERO-DIFF (layer5_execution · core/config · core/secrets · live_preflight · small_live · soak_demo)
orders          ZERO          push NOT DONE
```

Read-only commands used: `git log -S` / `git log --oneline` over `src`, repo-wide
`rg` over `src tests docs scripts data config`, artifact reads under
`data/foundation_runs/` and `docs/research/`, `codegraph explore`, and
`python -m pytest` on existing test files. No download, no run creation.

---

## 3. Robustness Architecture Discovery

### 3.1 ROBUSTNESS IMPLEMENTATION MAP

| # | Implementation | Plane / status | Object | Statistic | Partition | Pass condition | Artifact | Consumer |
|---|---|---|---|---|---|---|---|---|
| 1 | `research_foundation_run.build_criterion_artifacts` → `regime-sliced-edge-v1` (`src/sigforge/application/research_foundation_run.py:146-155`) | run-defined (VS-02B legacy path) | LONG-only edge by volatility-median regime | `_edge_stats(..., min_edge_bps=22.0)` | vol-median split | **none** | `criterion/robustness.json` | existence + sha256 only |
| 2 | `docs/audits/2026-08-27-h-xsec-official-evidence/robustness_result.json` + `scripts/h_xsec_4h_robustness.py` | research-only, `AUTHORITY=NONE` | H-XSEC-4H-k24-h24 cell | cost sensitivity 1.5x/2x, BTC exposure/beta, degraded parameters | pre-declared check list | PASS / WEAK / FAIL (research verdict) | `robustness_result.json` | none (audit) |
| 3 | IC claim plane stability gate (`alpha/claim_stats.py:104,134`, `alpha/claim_policy.py:21`, `alpha/decay.py:44`) | **ADOPTED** (ADR-0514 D2, CLOSED default) | normalized IC series of one window | `rolling_ic_stability` | rolling windows | `stability >= 0.60` AND-gated | claim verdict windows | `evaluate_claim` (IC plane) |
| 4 | per-regime / cross-regime claim types (`alpha/claim_verdict.py:117-127`) | ADOPTED as *types*, evidence **NOT implemented** | per-regime slice / cross-regime aggregation | — | declared vs measured regime | — | — | short-circuit `INSUFFICIENT` (`regime_slice_evidence_missing`, `cross_regime_evidence_missing`) |
| 5 | event qualification verdict (`application/event_qualification_verdict.py:127`) | non-canonical code path | "stability diagnostic availability" | — | — | `PASS if stability_recorded` | EVQ result | forbidden to adopt (A1 decision) |
| 6 | `application/canonical_research_measurement.py:232 filter_events_by_regime` | primitive (not a criterion) | events filtered by PIT regime label | — | PIT window ending at signal bar, lookback | — | — | measurement/evidence builders |

Answers to the 12 required questions:

```text
 1 canonical robustness object ................. NO (directional plane)
 2 canonical robustness statistic .............. NO for bps returns
                                                 YES for IC series (rolling_ic_stability, ADR-0514 CLOSED)
 3 canonical input population .................. NO (directional)
 4 canonical partition method .................. primitives exist (PIT regime label, cycles/thirds);
                                                 not adopted as a criterion partition
 5 canonical minimum sample rule ............... NO for the directional criterion
                                                 (IC plane uses slice sample_n >= 200; measurement floor n=10 is a code default)
 6 canonical pass condition .................... NO for the directional criterion
 7 canonical producer .......................... NO (only the run-defined VS-02B artifact and a research-only script)
 8 canonical artifact contract ................. NO
 9 canonical validator ......................... NO (existence + sha256 only)
10 canonical Qualification consumer ............ slot exists (QUALIFICATION_CRITERIA), semantics absent
11 historically governance-approved robustness? IC plane only: ADR-0514 stability >= 0.60 (IC domain);
                                                 cross-regime robustness explicitly deferred to a future XREG ADR
12 conflicting definitions? ................... YES — four distinct notions coexist (see 3.3)
```

### 3.2 Why `regime-sliced-edge-v1` was rejected — split by cause

```text
a) statistical definition ....... partial: it computes per-regime `_edge_stats`, but
                                 declares NO pass condition at all, so it is not a criterion
b) scope ......................... LONG-only (`p.raw_prob > 0.5`); a directional claim is
                                 per direction, so the artifact cannot speak for a SHORT claim
c) embedded threshold ............ `min_edge_bps = 22.0` is the Certification bar used inside
                                 a research artifact — a plane violation, not a statistical defect
d) same-dataset slicing .......... partition of the claim's own population; not independent data
e) producer ownership ............ produced by the research-foundation run (VS-02B legacy path),
                                 not by a criterion owner; the run's own evaluator contract
                                 records `cost_bps 17.0 / cert_bar_bps 22.0 / horizon 6`
f) verification ................... existence + sha256 only — the producer's semantic claim is
                                 never independently checked
g) governance authority .......... never adopted; `A2-DIRECTIONAL-CLAIM-CONTRACT.md` §2.9 records
                                 it as "NOT a canonical directional robustness criterion"
```

```text
CONCLUSION  the rejection is NOT merely "authority = NONE". It is a conjunction of
            (no pass condition) + (direction-scoped object) + (wrong-plane threshold) +
            (no criterion owner) + (no independent verification). Those defects are
            separable, and a Human decision could in principle define a canonical
            criterion that reuses the *primitive* (PIT regime slicing) without
            inheriting any of those six defects — or could define something else.
```

### 3.3 The four coexisting robustness notions (the reason code cannot decide)

```text
N1  slice-level claim type ....... per-regime claim with declared==measured and slice n >= 200
                                  (ADR-0514 / ADR-0509, IC plane; evidence NOT implemented)
N2  stability statistic .......... rolling_ic_stability >= 0.60 on a normalized IC series
                                  (ADR-0514 Statistical Requirements item 5, CLOSED; IC plane)
N3  cross-regime robustness ...... an independent CLAIM TYPE that "must rely on future
                                  cross-regime aggregation evidence (XREG ADR)";
                                  an "all" baseline must NOT stand in for it (ADR-0514 D4, frozen baseline)
N4  stress/perturbation review ... cost 1.5x/2x, beta/correlation, degraded parameters
                                  (H-XSEC research-only, AUTHORITY=NONE)

FACT  none of N1..N4 is a directional bps-return robustness criterion, and the
      directional plane (A2) records R1 as DEFERRED.
```

### 3.4 Robustness primitives (fact table)

| Primitive | Owner | Input | Output | Existing consumer | Canonical? | Relevant to robustness? |
|---|---|---|---|---|---|---|
| `filter_events_by_regime` (`canonical_research_measurement.py:232`) | application | bars + events + `label_fn` + lookback | events whose PIT label matches | measurement/evidence builders | primitive, PIT-safe | yes (partition mechanism only) |
| `label_regime_from_bars` / `annotate_regime_labels` / `RegimeLabelStore` (`alpha/regime_label.py:132,186`) | alpha | OHLCV window ending at ts | regime label row (`label_version`, `source`) | `cli/alpha.py`, tests | ADOPTED (ADR-0509/0510, HR-3 PIT) | yes (partition labels + provenance) |
| `_edge_stats` (`alpha/evidence_pipeline.py:294`) | alpha | returns_bps, cost, min_samples, min_edge_bps | edge_bps, CI (1.96*SE), `certified` | evidence/claim paths | ADOPTED (measurement statistic) | yes (per-partition statistic) |
| `rolling_ic_stability` (`alpha/decay.py:44`) | alpha | IC series | stability float | `claim_stats.window_claim_stats` | ADOPTED (ADR-0514) | yes, but IC domain |
| `circular_block_bootstrap_means` / `_bootstrap_ci` (`alpha/claim_stats.py:46,76`) | alpha | observations, level, R, seed | CI bounds | claim plane | ADOPTED (claim CI) | as a CI construction only |
| `bootstrap_mean_ci` (`research/evaluator.py:114`) / `time_block_bootstrap_mean_ci` (`research/wave2b.py:51`) | research | returns, block | CI | research scripts | research plane | as a CI construction only |
| `walkforward_oos_indices` (`layer2_forecast/training/purged_cv.py:19`) | forecast | indices, purge/embargo | OOS index folds | forecast training | ADOPTED (forecast plane) | as a split mechanism only |

---

## 4. Replication Architecture Discovery

### 4.1 What the system actually calls replication

| # | Implementation | Status | What it compares | Independence | Verdict of the discovery |
|---|---|---|---|---|---|
| 1 | `research_foundation_run.build_criterion_artifacts` → `cycle-agreement-v1` (`research_foundation_run.py:156-163`) | run-defined, **rejected** | sign agreement of the three chronological thirds of the run's own population | none (same dataset) | explicitly "NOT independent replication" (A2 contract §2.9) |
| 2 | `scripts/h_xsec_4h_replication.py` (Phase 2 "INDEPENDENT replication") | research-only, `AUTHORITY=NONE` | per-metric `first` vs `replicated` with `tolerance_bps = 1e-6` (counts exact) | **implementation**, not data: own CSV loading, own common grid, own ranking, own funding alignment; params frozen in the pre-registration; first-round results used only for comparison | a **re-implementation / determinism check on the same data**, not out-of-sample replication. Its output is a delta/tolerance table (`replication_result.json`), and it is not a criterion |
| 3 | `application/event_qualification_verdict.py:126` | non-canonical code path | maps the SHORT directional gate to the `replication` criterion | none | forbidden to adopt (A1 decision §4) |
| 4 | IC claim plane persistence (`alpha/oos_split.py`, `claim_policy.min_oos_cycles = 3`) | **ADOPTED** | >= 3 independent real OOS cycles, contiguous non-overlapping calendar-day windows re-derived from `data_cutoff`; each window must reach `sample_n >= 200`; cross-cycle same-sign IC with CIs not crossing 0 | time-disjoint windows inside the same dataset | an adopted *independence* notion ("independent = OOS windows do not overlap"), belonging to the IC claim plane; it is not named replication |

Answers to the 12 required questions:

```text
 1 how is replication defined today? ............ for the qualification criterion: NOT defined
                                                  (two run-defined/research-only artifacts and one forbidden mapping exist)
 2 independence contract ........................ NO for the qualification criterion
                                                  YES inside the IC claim plane (time-disjoint OOS cycles)
 3 minimum unit of independence ................. IC plane: one non-overlapping OOS cycle window
 4 can DatasetIdentity express a second dataset?  YES — per-instance, content-addressed
 5 can ReplayManifest express a second dataset?   YES — bound to dataset_ref + byte/logical identity
 6 can ResearchRun express a replication run?     YES — research_run_id hashes run_kind + research_unit_ref
                                                  + lock_sha256 + dataset_identity_fingerprint (+ ...)
 7 can EvidenceIdentityV1 express replication?    YES — bound to the run/sequence/direction trace
 8 is a new identity namespace needed?            NO — capability exists (requirement: a new *instance*)
 9 historical second-dataset instances?           YES, several foundation-run datasets exist
10 cross-symbol / cross-window instances?        YES structurally: h03-v1/v1b = binance-futures-solusdt-1h;
                                                  e2e-real-1 / vs02b-h03 / vs02c-h03-foundation = binance-spot-btcusdt-1h
                                                  with three *different* windows (500 bars, 1000 bars, 1000 bars)
11 are any of them governance-designated replication? NO
12 research-only implementations that must not be canonicalised?  YES: cycle-agreement-v1,
                                                  h_xsec_4h_replication.py, EVQ's criterion mapping
```

```text
Identity capability check (read-only):
  DatasetIdentity   dataset_ref · dataset_sha256 · dataset_identity_fingerprint · window
                    (contracts/l1_dataset_truth.py:108; application/dataset_manifest.py:83)
  ReplayManifest    replay_ref · dataset_ref · dataset_byte_identity · dataset_logical_identity
                    · provider_id · normalization_version · clock_semantics (contracts/l1_replay_manifest.py:37-38)
  ResearchRun       content-addressed on run_kind · research_unit_ref · lock_sha256 ·
                    dataset_identity_fingerprint (contracts/research_run.py:3-9,99-115)
  => the architecture already supports "primary research + independent replication research"
     as two instances. The gap is semantic (what counts as independent, and what must match),
     not identity-capability.
```

```text
DATA ACQUISITION: no new dataset was downloaded and none was created. If a Human
decision requires a second acquisition, symbol / interval / window / provider remain
Human-owned and are not selected here (§18 of the order).
```

---

## 5. Multiplicity Architecture Discovery

### 5.1 The lifecycle, state by state (which paths produce / consume each state)

| State | Produced by | Consumed by | Reachable today? |
|---|---|---|---|
| `NOT_REQUIRED` | `evaluate_multiplicity` when `tests_conducted <= 1` (`multiplicity_governance.py:58-64`) | `build_qualification_result` → PASS (`qualification_result_producer.py:79-86`) | **yes** |
| `BLOCKED` | `evaluate_multiplicity` when `tests_conducted > 1` and no declared method (`:65-73`) | → FAIL | **yes** |
| `DECLARED` | `evaluate_multiplicity` with a declared method and **no** `adjusted_statistics_ref` (`:74-86`) | → NOT_RUN | **yes** (this is H03's current state) |
| `COMPUTED` | same function **with** `adjusted_statistics_ref` (`:74-77`) | → NOT_RUN | **in principle only** — the single caller passing the ref is a test (`tests/test_rg05_attempt_governance.py:426`) |
| `VERIFIED` | **nothing** — repo-wide grep finds `VERIFIED` only in the status tuple, the type literal and the module docstring of `multiplicity_governance.py` | → PASS | **no producer exists** |

```text
producer of the family record ... application/directional_claim.py:310-360
                                  directional_family_multiplicity(measurements=...)
                                  (p-values from the existing one_sided_p_value; Holm via holm_step_down)
caller in the real run .......... application/h03_event_claim.py:353-358
                                  evaluate_multiplicity(tests_conducted, enumerated_attempt_count,
                                  correction_method)  <-- no adjusted_statistics_ref => DECLARED
artifact ........................ data/foundation_runs/vs02c-h03-foundation/directional_claim/multiplicity.json
                                  {directions [-1,1], tests_conducted 2, enumerated_attempt_count 1,
                                   p_values [0.649507, 0.044353], holm_reject [false,false],
                                   correction_method holm-bonferroni, multiplicity_status DECLARED}
contract-locked at .............. statistical_contract_v2.json: multiplicity_governing_plane CLAIM_PLANE,
                                  multiplicity_m 2, multiplicity_method HOLM_BONFERRONI,
                                  multiplicity_superseding_declaration status DECLARED
other producer (unused) ......... application/h03_statistical_inference.py:513 build_multiplicity_calculation
                                  -> artifact_kind h03-multiplicity-calculation-v1, governing_plane CLAIM_PLANE,
                                  m 2, alpha 0.05, holm_thresholds [0.025, 0.05], rejections,
                                  is_certification_verdict false; docstring: "the p-value derivation is NOT
                                  defined by the locked contract ... the caller supplies the two p-values".
                                  No production caller (tests only).
```

### 5.2 Reconciliation, binding, fingerprint

```text
reconciliation mechanism  `multiplicity_governance.reconcile_attempts:97` exists and is fail-closed
                          (UNREGISTERED_ATTEMPT / EXECUTED_GT_DECLARED / DUPLICATE_ATTEMPT_IDENTITY).
                          Its only callers are tests (test_rg05_attempt_governance.py:284,308,321,332):
                          it is NOT wired to the multiplicity status.
fingerprint / binding ... the family record is written as a plain JSON artifact consumed by
                          existence + sha256 only; there is no multiplicity-specific fingerprint
                          type and no binding object.
holm_reject consumers ... the H03 claim-family artifact stores `holm_reject`; a repo-wide search
                          finds it produced in `directional_claim.py:349` and consumed by nothing
                          in the qualification / certification chains.
```

### 5.3 Why the qualification producer only accepts `VERIFIED` / `NOT_REQUIRED`

```text
CODE        qualification_result_producer.py:79-86 maps ONLY that pair to PASS.
GOVERNANCE  CHG-2026-09-018 (RG-05 implementation, Human Gate 2026-09-17) records that exact
            binding as the authorized behavior: "VERIFIED/NOT_REQUIRED -> multiplicity criterion
            PASS; BLOCKED -> FAIL; DECLARED/COMPUTED -> NOT_RUN".
TEST        test_qualification_cannot_qualify_with_blocked_multiplicity asserts BLOCKED -> FAIL;
            test_qualification_multiplicity_verified_passes actually asserts COMPUTED -> NOT_RUN
            (its name is misleading: no test in the repository asserts a PASS through VERIFIED).
```

### 5.4 What `multiplicity = PASS` means today (the D-R3B question, answered by facts)

```text
A. correction / accounting verified?   <-- this is what the code implements
B. family-wise statistical rejection?  <-- NOT implemented; `holm_reject` is consumed nowhere
C. both?                               <-- not supported by any code path
D. something else?                     <-- no evidence

code evidence        : the mapping is status-only; no branch reads rejections.
test evidence        : BLOCKED->FAIL and COMPUTED->NOT_RUN are asserted; PASS-through-VERIFIED is not.
governance evidence  : CHG-2026-09-018 records the same binding as the authorized implementation.

CONSEQUENCE (fact, not a judgment): under the current semantics a family whose correction was
applied and independently verified yields PASS even when every null survives the correction.
For H03 (m = 2, alpha 0.05) that means `holm_reject = [false, false]` coexists with a
potentially PASS multiplicity criterion once a VERIFIED act exists.
```

---

## 6. Research Unit / LOCK Discovery

```text
FACT — canonical resolver contract (application/research_unit_resolver.py:18-70)
  a document is accepted as a LOCK only if it carries
      identity_state == "FROZEN", classification_state == "FINAL", lock_state == "LOCKED",
      lock_sha256 = sha256(canonical(document minus lock_sha256)),
      identity_sha256 = sha256(canonical(identity payload)),
      resolvable dataset refs, a non-empty evaluation_contract, and (optionally) a matching
      admission binding. Any deviation raises a named fail-closed error
      (RESEARCH_UNIT_ARTIFACT_MALFORMED / NOT_ADMITTED / LOCK_FINGERPRINT_MISMATCH / ...).

FACT — real LOCK artifacts at HEAD
  docs/research/BM-EDGE-ROUNDTRIP-1/lock.json          identity_state FROZEN · classification_state FINAL ·
                                                       lock_state LOCKED · classification R2 · human_approval present
  docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/lock.json  same shape
  docs/research/H-BBO-CD-BTCUSDT-H6/admission.json     admission present, NO lock.json
  docs/research/rcs-11/research_unit_lock.json         lock_state LOCKED but NO identity_state/classification_state
                                                       -> would be rejected by the resolver as NOT_ADMITTED

FACT — how a LOCK is produced: there is no application-layer LOCK producer; the artifacts were
  written by research scripts (`scripts/research/rg05_v2_lock.py` builds lock_state LOCKED and a
  supersedes chain) and by the futures/BM-EDGE workflow (`scripts/bm_edge_futures_declaration_write.py`
  reads admission.json). LOCK creation is therefore a *human-authorized research act*, not a
  runtime capability.

FACT — H03
  data/foundation_runs/vs02c-h03-foundation/no_unit_lock.json is written by the canonical entry
  producer itself (`application/canonical_research_entry.py:311-340`, kind
  `vs02b-no-unit-lock-declaration-v1`) and states: "The sha256 of THIS document ... MUST NOT be
  interpreted as a unit LOCK or admission." It carries no identity_state / classification_state /
  lock_state, so the canonical resolver would reject it.

FACT — why Qualification demands a lock
  `build_qualification_result` computes `locked = bool(research_unit_lock_sha256)` and requires it
  for QUALIFIED (`qualification_result_producer.py:88-95`); `verify_qualification_result` likewise
  only checks `if not result.research_unit_lock_sha256: UNIT_NOT_LOCKED`
  (`qualification_result_verifier.py:56-64`). The requirement is therefore *mechanical non-emptiness*;
  nothing in the chain resolves or validates that the hash denotes a real LOCK.

DEPENDENCY
  producing robustness / replication / multiplicity artifacts for the H03 run does NOT require a
  unit LOCK; qualifying (QUALIFIED) does not require a *real* LOCK either, only a non-empty hash.
  A real LOCK matters to Candidate/Certification meaning (ResearchRun and EvidenceIdentityV1 both
  hash `lock_sha256` into their identity, so a later real LOCK would produce different identities
  and therefore a different run/evidence lineage).

OPEN DECISION (Human, not decided here): whether H03 should be admitted and LOCKed at all, and if
  so under which classification; and whether the project wants the qualification producer/verifier
  to distinguish a real LOCK from a no-unit declaration (that second question would be a
  Qualification-semantics change, which the current orders forbid).
```

---

## 7. Qualification Contract Discovery

```text
QualificationResult -> Candidate -> EvidencePackage -> Certification
```

| Step | Hard requirement (code) | Evidence | Classification |
|---|---|---|---|
| Qualification | `claim_status == CLAIMED` AND all four criteria PASS AND non-empty `research_unit_lock_sha256` (`qualification_result_producer.py:88-95`); `INSUFFICIENT` only from `claim_status == INSUFFICIENT` | producer + verifier | **hard** for QUALIFIED |
| criterion artifacts | resolved by existence + sha256; missing → NOT_RUN; mismatch → FAIL | `:58-73` | **hard** mechanically, **statistically unvalidated** |
| multiplicity slot | governed by the provided governance object instead of the artifact, when present | `:75-86` | **hard** |
| Candidate | `form_candidate` raises `QUALIFICATION_RESULT_NOT_QUALIFIED` unless `qualification_status == "QUALIFIED"` (`application/candidate_formation.py:41-42`) | code | **downstream** requirement (does not define the criteria) |
| EvidencePackage | `build_evidence_package_from_alpha_evidence` requires `evidence.evidence_gate_passed` (`application/evidence_package_producer.py:43`) — the 22 bps AlphaEvidence flag | code | **downstream** |
| Certification | `evaluate_certification` requires fingerprint + candidate/research_run/hypothesis ids; qualification-backed criteria are forced `NOT_RUN` without a resolvable `qualification_result_ref`; integrity criteria require `mechanical_checks`; `evaluate_evidence_package` additionally resolves evidence type and canonical economic binding | `research_certification.py:34-38,79-115,287-320` | **downstream** |

```text
IMPORTANT (order §11): none of the Candidate / Certification conditions may be back-projected
into the definition of robustness / replication. The only hard, plane-local requirements are the
four criteria + CLAIMED + a non-empty lock hash.
```

---

## 8. Existing Architecture Patterns

| Pattern | Exists? | Where | Notes |
|---|---|---|---|
| **A** measurement → artifact → fingerprint → verifier → consumer | **YES, mature** | `qualification_result_verifier.py`, `measurement_qualification_verifier.py`, `dataset_manifest.verify_dataset_identity`, `l1_dataset_integrity.verify_day_dataset_bytes`, `research_run_store.verify_run_binding/references`, `evidence_binding.verify_canonical_economic_binding`, `evidence_envelope.verify_fingerprint` | fingerprint recomputation + binding checks are the project's default verification shape |
| **B** producer → declared state → independent verification → verified state | **YES, in the certification plane** | `certification_provenance.verify_certification_provenance` (single trust root: existence/schema/fingerprint recomputation/ref match), `candidate_provenance.verify_candidate_provenance_binding`, `production_execution_authorization_verifier`, and `research_certification`'s rule that integrity criteria PASS only with mechanically recomputed `mechanical_checks`, never producer self-attestation | this is the closest existing host for a multiplicity `VERIFIED` act; note it is *recomputation of declared values*, not a re-measurement |
| **C** primary dataset → independent dataset → same measurement → comparison | **NO (canonical)** | only `scripts/h_xsec_4h_replication.py` (research-only, `AUTHORITY=NONE`) and the same-dataset `cycle-agreement-v1` | the architecture to *carry* it exists (identity types), the canonical pattern does not |
| **D** Research Unit → admission → LOCK → evaluation_contract → Qualification | **YES** | `docs/research/*/admission.json` + `lock.json` + `research_unit_resolver` (requires FROZEN/FINAL/LOCKED + evaluation_contract) | adopted for BM-EDGE units; H03 deliberately has no unit and carries a no-unit declaration instead |

```text
Reuse consequence (fact only): a D-R3A verification act has an existing host pattern (B);
a D-R2 replication would have to build pattern C — the identity primitives exist but the pattern
does not; a D-R1 robustness criterion has primitives (PIT labels, `_edge_stats`) but no pattern.
```

---

## 9. Criterion Producer / Verifier Matrix

| Criterion | Semantics (adopted?) | Producer | Artifact | Verifier | Store | Consumer | Missing layer |
|---|---|---|---|---|---|---|---|
| `oos` | YES (claim plane) | `directional_claim_to_qualification` (`directional_claim.py:271-283`) | `directional_claim/<d>/measurement.json` | existence + sha256 (`qualification_result_producer.py:58-73`) | `QualificationResultStore` | `build_qualification_result` | none |
| `robustness` | **NO** (directional plane) | none canonical (rejected `regime-sliced-edge-v1`; research-only h-xsec script) | none | existence + sha256 only | — | idem | **semantics first**, then producer/artifact |
| `replication` | **NO** (qualification criterion) | none canonical (rejected `cycle-agreement-v1`; research-only h-xsec script) | none | existence + sha256 only | — | idem | **semantics first**, then producer/artifact (+ data authority if a second acquisition is required) |
| `multiplicity` | method/family/p-value source YES; **verification act NO** | `directional_family_multiplicity` + `evaluate_multiplicity` | `directional_claim/multiplicity.json` (DECLARED) | existence + sha256 only; **no producer can emit VERIFIED** | — | idem | **the verification act** (a host pattern already exists) |

```text
Where the gap is, per criterion (no default assumption of "missing producer"):
  robustness   : semantic definition  -> producer -> artifact -> (verification optional per decision)
  replication  : semantic definition  -> producer -> artifact -> second dataset (if required)
  multiplicity : verification act only (semantics closed; producer and artifact exist)
  qualification: no gap (contract is compatible with every outcome above)
```

---

## 10. Decision Necessity Matrix

| Decision | Current canonical fact | Existing capability | Missing semantic | Missing engineering | Human decision truly required? |
|---|---|---|---|---|---|
| **D-R1** robustness | directional robustness undefined; four coexisting notions in other planes (N1–N4); the only in-tree artifact is rejected for six separable reasons | PIT regime labels + store, `filter_events_by_regime`, `_edge_stats`, cycle/block primitives, IC-plane stability statistic | **YES** — object, partition, statistic, pass condition, minimum evidence for the bps-return directional plane | producer + artifact + wiring | **YES** (>1 legitimate, mutually exclusive semantics; code cannot select one) |
| **D-R2** replication | qualification `replication` undefined; IC plane has an adopted independence notion (time-disjoint OOS cycles); the h-xsec precedent measures implementation determinism on the same data | identity types already express a second dataset/run/evidence (new instances, no new namespace); 35-day OOS window splitter exists in the IC plane | **YES** — what independence dimension is required and what must match/compare | producer + artifact + (a second dataset if required) | **YES** (semantics) + **DATA ACQUISITION REQUIRED** if the chosen option needs a new dataset |
| **D-R3A** multiplicity verification | `VERIFIED` is vocabulary only; nothing produces it; the consumer mapping is `VERIFIED`/`NOT_REQUIRED -> PASS`; reconciliation exists but is unwired | certification-plane pattern B (independent recomputation, no self-attestation) + verifier modules | **YES** — what act sets `VERIFIED`, who performs it, what object is verified, what artifact proves it | verifier implementation (small) | **YES** (two candidate acts both have precedents; governance does not define the qualifying fact) |
| **D-R3B** multiplicity PASS meaning | PASS = correction/accounting applied and verified; `holm_reject` is produced but consumed nowhere; the mapping is fixed by code + CHG-2026-09-018 | the same mapping is implemented and tested | **NO** | none | **NO** |
| **D-R4** unit / LOCK | real LOCK contract = FROZEN + FINAL + LOCKED + fingerprint + evaluation_contract; two real LOCKs exist; H03 carries a no-unit declaration whose hash merely satisfies the mechanical non-empty check | resolver + real lock artifacts + admission artifacts | **YES** — whether H03 should be admitted/LOCKed (a governance/identity act) | LOCK artifact creation if the answer is yes | **YES**, but **not a precondition of this slice** (separate identity decision; it gates Candidate/Certification meaning) |

---

## 11. Human Decision Reduction

```text
BEFORE (VS-02D Phase A package)   D-R1 · D-R2 · D-R3A · D-R3B · D-R4
AFTER  (Phase A.1 discovery)      D-R1 · D-R2 · D-R3A           (+ D-R4 as a separate identity decision)

removed as decided ............... D-R3B — accounting semantics are fixed by code, tests and CHG-2026-09-018
reclassified ..................... D-R4 — not a blocker of criterion work; a separate unit-identity decision
narrowed ......................... D-R3A — the method, family, alpha and p-value source are closed; only the
                                   verification act is open, and the host pattern already exists
confirmed ........................ D-R1, D-R2 — genuinely undecidable from the repository
newly recorded as NOT a decision .. "does a second dataset need a new identity namespace?" -> NO (capability exists)
newly recorded as NOT a decision .. "must Candidate/Certification conditions shape the criteria?" -> NO (order §11)
```

Phase B of VS-02D asked for `DEC-R1 / DEC-R2 / DEC-R3A / DEC-R3B`. Per this discovery,
`DEC-R3B` requires no Human answer: the current semantics is already unique, and changing it
would be a *new* Qualification-semantics decision, not a confirmation.

---

## 12. Remaining Genuine Human Decisions

### D-R1 — robustness (YES)

```text
Question            What is the canonical robustness criterion for one direction's directional
                    EVENT claim: object, partition, statistic, pass condition, minimum evidence,
                    and producer?
Why code cannot
decide              Four mutually exclusive notions exist in the repository, each grounded in a
                    different plane (N1 slice-claim type, N2 IC stability statistic, N3 deferred
                    cross-regime claim type, N4 research-only stress checks). None of them is a
                    directional bps-return criterion, and the A1 decision forbids adopting another
                    plane's semantics by inference. Selecting one is a semantic act.
Existing facts      • directional robustness: undefined (A2 contract §2.9; A2 sheet §6 DEFERRED)
                    • IC plane: stability >= 0.60 ADOPTED (ADR-0514 §Statistical Requirements item 5)
                    • cross-regime robustness: explicitly deferred to a future XREG ADR; "all" may
                      not stand in for it (ADR-0514 D4 + frozen baseline)
                    • per-regime/cross-regime claim types: ADOPTED as types, evidence NOT implemented
                      (`claim_verdict.py:117-127` returns INSUFFICIENT with explicit reasons)
                    • run-defined `regime-sliced-edge-v1`: rejected for six separable reasons (§3.2)
                    • research-only H-XSEC checks: pre-declared stress list, PASS/WEAK/FAIL, AUTHORITY=NONE
                    • primitives available: `filter_events_by_regime`, `regime_label` + PIT store,
                      `_edge_stats`, block/cycle and bootstrap CI builders
Available options   A  PIT regime-slice stability of the claim's own event population
                    B  temporal sub-period / disjoint-cycle stability
                    C  parameter-perturbation stability (no declared H03 parameter grid exists;
                       perturbations are not independent samples)
                    D  leave undefined (robustness stays NOT_RUN)
Required Human
input               the chosen option *with* its pass condition, the treatment of an under-populated
                    partition, and the minimum evidence rule (the measurement floor n = 10 is a code
                    default with a recorded governance documentation gap, so it cannot be adopted silently)
```

### D-R2 — replication (YES)

```text
Question            What counts as independent replication for a directional EVENT claim, and what
                    must match or be compared between the primary and the replication research?
Why code cannot
decide              The only genuine precedent in the repository measures implementation determinism
                    on the same data, which the A2 contract already rules out as "independent
                    replication"; the adopted independence notion that does exist (non-overlapping
                    OOS cycles) belongs to the IC claim plane and the A1 decision separates the two
                    claim types. No canonical directional definition exists.
Existing facts      • `cycle-agreement-v1` = same-dataset thirds -> NOT independent replication
                    • `h_xsec_4h_replication.py` = own loader/grid/ranking/funding alignment, params
                      frozen in pre-registration, first-round results used only for comparison;
                      output = `delta_and_tolerance` with tolerance 1e-6 bps and exact counts
                      -> an implementation-independence / determinism check, research-only, AUTHORITY=NONE
                    • IC plane ADOPTED: OOS = time-disjoint + research freeze; persistence = >= 3
                      independent real OOS cycles; "independent" = non-overlapping OOS windows;
                      each window needs sample_n >= 200; cross-cycle same-sign IC, CIs not crossing 0
                    • identity types already express a second dataset/run/evidence as new instances
                    • historical second-dataset instances exist (h03-v1/v1b = SOLUSDT futures 1h;
                      e2e-real-1 / vs02b-h03 / vs02c-h03-foundation = BTCUSDT spot 1h with three
                      different windows), but none is governance-designated as replication
Available options   A  independent time segment (new DatasetIdentity + ReplayManifest + ResearchRun
                       + EvidenceIdentityV1; same symbol/interval)
                    B  independent symbol / market
                    C  independent dataset instance / provider
                    D  same-data independent re-implementation (the literal h-xsec precedent)
                    E  leave undefined (replication stays NOT_RUN)
Required Human
input               the chosen option, the comparison statistic and acceptance condition, and — for
                    A/B/C — the acquisition scope (symbol · interval · window · provider);
                    DATA ACQUISITION REQUIRED; nothing is downloaded by Codex
```

### D-R3A — multiplicity verification act (YES)

```text
Question            What act may set the family's status to VERIFIED, who performs it, what exactly
                    is verified, and what artifact records it?
Why code cannot
decide              `VERIFIED` exists only as vocabulary: no code path produces it, and no governance
                    text defines the qualifying fact. Two candidate acts each have a precedent in the
                    repository (independent recomputation of declared values in the certification
                    plane; ledger/enumeration reconciliation in RG-05, currently test-only), so the
                    choice is semantic, not derivable.
Existing facts      • method/family/alpha/p-value source CLOSED (Holm; M1-A; `one_sided_p_value`, P5-A;
                      statistical contract v2 records multiplicity_m 2 / HOLM_BONFERRONI / CLAIM_PLANE)
                    • reachable states: NOT_REQUIRED · BLOCKED · DECLARED · COMPUTED (test-only);
                      VERIFIED unreachable (no producer)
                    • consumer mapping: VERIFIED/NOT_REQUIRED -> PASS; BLOCKED -> FAIL; DECLARED/COMPUTED -> NOT_RUN
                    • H03 artifact is DECLARED only because the caller omits `adjusted_statistics_ref`,
                      although `p_values` and `holm_reject` are already stored
                    • existing verification pattern: certification plane requires mechanically
                      recomputed checks and never accepts producer self-attestation; separate verifier
                      modules exist (qualification / measurement-qualification / certification
                      provenance / candidate provenance / production-execution authorization)
                    • unused record producer: `h03_statistical_inference.build_multiplicity_calculation`
                      (claim-plane record, `is_certification_verdict = false`, caller-supplied p-values)
Available options   A  independent recomputation of the family's corrected statistics by a verifier
                       separate from the producer
                    B  ledger / enumeration reconciliation via the existing `reconcile_attempts`
                    C  leave undefined (multiplicity stays NOT_RUN for m >= 2 claims)
Required Human
input               the chosen act, the verifier's ownership, the artifact that proves verification,
                    and an explicit statement that the producer may not verify itself
```

### D-R4 — H03 unit / LOCK (YES, separate identity decision)

```text
Question            Should H03 be formally admitted and LOCKed as a Research Unit (and under which
                    classification), or remain historical research evidence?
Why code cannot
decide              Admission and LOCK are governance/identity acts in this project (lock artifacts
                    carry a `human_approval` field and are produced by research scripts, not by a
                    runtime capability). No code path derives a classification or an
                    `evaluation_contract` for H03.
Existing facts      • LOCK = identity_state FROZEN + classification_state FINAL + lock_state LOCKED +
                      lock_sha256/identity_sha256 recomputation + resolvable dataset refs + non-empty
                      evaluation_contract (resolver contract)
                    • real LOCKs exist (BM-EDGE-ROUNDTRIP-1, BM-EDGE-FUTURES-ROUNDTRIP-1; classification R2)
                    • H-BBO-CD-BTCUSDT-H6 has an admission but no LOCK; rcs-11's lock lacks the
                      identity/classification states and would be rejected by the resolver
                    • H03's `no_unit_lock.json` is written by the canonical entry producer and states
                      it must not be interpreted as a LOCK; the resolver would reject it
                    • Qualification requires only a *non-empty* lock hash, so H03's declaration
                      currently satisfies the mechanical requirement
Dependency          criterion work for this run does NOT depend on D-R4; a real LOCK changes the
                    run/evidence identity lineage (ResearchRun and EvidenceIdentityV1 hash lock_sha256)
Required Human
input               admit / not admit; if admit: classification, evaluation_contract, dataset refs and
                    approval — or an explicit decision that this slice proceeds without a unit LOCK
```

### For each NO

```text
D-R3B — does multiplicity PASS require family-wise rejection?
  Existing canonical fact : PASS means the correction was applied and independently verified
                            (accounting), not that the nulls were rejected.
  Evidence                : code  — `qualification_result_producer.py:79-86` maps by status only and
                                    never reads rejections
                            test  — `test_qualification_cannot_qualify_with_blocked_multiplicity`
                                    (BLOCKED -> FAIL) and `test_qualification_multiplicity_verified_passes`
                                    (COMPUTED -> NOT_RUN; no repository test asserts VERIFIED -> PASS)
                            govern.— `CHG-2026-09-018` records that exact mapping as the authorized
                                    RG-05 implementation (Human Gate 2026-09-17)
  Why no decision needed  : a single canonical implementation, its tests and the governing ledger
                            row agree; no competing semantics exists. Changing it would be a *new*
                            Qualification-semantics decision (currently forbidden), not a confirmation.

"does an independent replication dataset require a new identity namespace?"
  Existing canonical fact : NO — DatasetIdentity / ReplayManifest / ResearchRun / EvidenceIdentityV1
                            are per-instance content-addressed types.
  Evidence                : `contracts/l1_dataset_truth.py:108`, `contracts/l1_replay_manifest.py:37-38`,
                            `contracts/research_run.py:3-9,99-115`, `contracts/evidence_identity.py:183`
  Why no decision needed  : a new instance of an existing type is not a new namespace, so no identity
                            decision is required for replication (only the semantic one, D-R2).
```

---

## 13. No-Go / Stop Conditions

```text
observed in this phase                                          status
  Frozen Zone diff .............................................. NONE (ZERO-DIFF)
  source / test / contract / governance / config writes .......... NONE
  new dataset downloaded or created .............................. NONE
  new ResearchRun / criterion artifact / claim / identity ........ NONE
  critical contract unreadable ................................... NO (all read successfully)
  architectural facts in unresolvable conflict .................... NO — the conflicts found (§3.3)
                                                                   are *semantic* conflicts between
                                                                   planes, which is exactly why D-R1
                                                                   requires a Human decision
  decision pre-empted by the agent ................................ NONE

carried forward as boundaries (do not violate in the next slice)
  do not promote `regime-sliced-edge-v1`, `cycle-agreement-v1`, the h-xsec scripts, or the EVQ
  criterion mapping to canonical semantics
  do not transfer the IC-plane stability threshold or the IC persistence rule into the directional
  plane by inference
  do not invent a per-partition measurement floor, a replication tolerance, or a verification act
  do not let Candidate / Certification conditions shape the criteria
  do not change `qualification_result_producer.py` semantics, thresholds, or the QualificationResult contract
```

---

## 14. Tests

```text
read-only verification only; no test was added or modified.

  rtk pytest tests/test_rg05_attempt_governance.py tests/test_holm.py
             tests/test_qualification_result.py tests/test_qualification_runtime_chain.py
             tests/test_a2_directional_claim.py tests/test_vs02c_h03_claim_qualification.py -q
  => 117 passed

Interpretation: the existing multiplicity / qualification / claim suites are green at HEAD, so the
facts recorded above describe a system whose tests pass — the gap is missing semantics, not a
regression. No full-suite run was performed in this phase.
```

---

## 15. Frozen Zone

```text
git status --short -- src/sigforge/layer5_execution src/sigforge/core/config/binance_env.py \
    src/sigforge/core/secrets src/sigforge/application/live_preflight.py config/small_live config/soak_demo
=> empty

FROZEN ZONE = ZERO-DIFF
```

---

## 16. Final Verdict

```text
VS-02D-A1 Verdict: READY_FOR_HUMAN_DECISION

Human Decisions Required:
  D-R1   YES
  D-R2   YES   (plus DATA ACQUISITION REQUIRED for the options that need a second dataset)
  D-R3A  YES
  D-R3B  NO    (already uniquely determined: accounting semantics)
  D-R4   YES   (separate unit-identity decision; NOT a precondition of this slice)

For each YES:  see section 12 (question · why code cannot decide · existing facts · available
               options · required Human input), with the necessity basis in section 10.
For each NO:   see the "For each NO" block at the end of section 12 (canonical fact · evidence ·
               why no decision is required).

Implementation performed:     NO
New dataset downloaded:       NO
New artifacts produced:       NO (this report only)
Human decision invented:      NO
Option recommended:           NONE (none is recommended in this phase)
Frozen Zone:                  ZERO-DIFF
Commit / Push:                NOT DONE / NOT DONE
Candidate / EvidencePackage / Certification / Authority / Execution: NOT ENTERED
Real orders:                  ZERO

Deliverable path note: this file is written to `docs/system-reconstruction/12-vs02d/` exactly as
the Phase A.1 order specifies. The VS-02D main report remains at
`docs/system-reconstruction/13-vs02d/VS-02D-qualification-criteria-closure.md` (untouched here).
```
