# VS-02D — Human Decision Record (Phase A.2)

> **STATUS: PROPOSED — NOT YET ADOPTED.**
> Nothing in this document is an adopted governance decision, a contract, or an
> implementation authorization. Every item marked `PROPOSED` becomes binding only
> if the Human explicitly approves it (section 11).
> **Type:** decision-record preparation. No source code, contract, governance,
> ADR, data or artifact was created or modified.
> **Baseline:** `master` @ `33b8066`, 2026-10-01. Frozen Zone ZERO-DIFF.
> **Inputs (read-only):** `docs/system-reconstruction/12-vs02d/VS-02D-PHASE-A1-ARCHITECTURE-DISCOVERY.md`
> (Phase A.1), the VS-02D Phase A package
> (`docs/system-reconstruction/13-vs02d/VS-02D-qualification-criteria-closure.md`),
> and the ADR / contract / governance sources cited in each section.

---

## Phase A.3 Status (current — supersedes the A.2 status block below)

```text
Phase A.3 Status:   ADOPTED FOR D-R1 / D-R2 / D-R3A
Human Approval:     EXPLICITLY RECEIVED
Implementation:     NOT AUTHORIZED
D-R4:               OPEN
```

```text
D-R1  = ADOPTED
D-R2  = ADOPTED   (Temporal Replication + Cross-Market Replication both approved as dimensions)
D-R3A = ADOPTED   (independent multiplicity verification)
D-R3B = ADOPTED / NO NEW DECISION
D-R4  = OPEN / SEPARATE HUMAN DECISION
```

```text
ADOPTED != ALL PARAMETERS DECIDED
ADOPTED != IMPLEMENTATION AUTHORIZED

The A.2 sections below are preserved verbatim as the pre-approval proposal record;
every field they marked `HUMAN APPROVAL REQUIRED` remains unresolved unless
section A.3 (at the end of this document) records an explicit approval.
```

> The A.2 status block immediately below describes the state **before** approval
> and is kept unchanged as history.

---

## 1. Executive Summary

```text
VS-02D Phase A.2 = READY_FOR_HUMAN_APPROVAL

D-R1  = PROPOSED                  (PIT regime robustness + temporal supporting evidence)
D-R2  = PROPOSED                  (Temporal Replication + Cross-Market Replication dimensions)
D-R3A = PROPOSED                  (Independent statistical verification of the multiplicity family)
D-R3B = ADOPTED / NO NEW DECISION (accounting semantics already fixed by code + tests + CHG-2026-09-018)
D-R4  = SEPARATE HUMAN DECISION   (H03 unit / LOCK; not a prerequisite of this decision slice)

Implementation = NONE · New Dataset = NONE · New Artifact = NONE · Source/Test/Contract/Governance
changes = NONE · Frozen Zone = ZERO-DIFF · Commit = NOT DONE · Push = NOT DONE
```

Three proposals are put forward for approval. Each is grounded in Phase A.1's
code facts, reuses existing primitives or existing architecture patterns, and
deliberately leaves every *threshold*, *pass condition* and *scope* value to the
Human. Where the repository has no legal place to express a required outcome
(for example a verification failure state), this document records the gap instead
of inventing a value or a state.

---

## 2. Source of Authority

```text
this document            PROPOSAL ONLY — it decides nothing (rule §2 of the Phase A.2 order)
approving authority      Human, per decision, via the checklist in section 11
recorded later as        an adopted governance decision (own document + Change Ledger row)
                         — NOT created by this phase (§1 hard boundary)
governing precedence     Accepted ADR > docs/architecture/constitution.md >
                         docs/governance/2026-09-sigforge-development-constitution.md >
                         research-unit admission / qualification-and-planes documents >
                         any decision record produced from this proposal
relevant adopted sources consulted (read-only)
  ADR-0514  alpha validity claim gate        (claim plane: OOS, regime semantics, persistence/decay, ClaimPolicy)
  ADR-0509 / ADR-0510  regime slicing + PIT label pipeline
  CHG-2026-09-018 (RG-05 multiplicity governance) · CHG-2026-09-023 (RG-06 / Holm)
  HG-QR-01..13 qualification result lineage · DEC-CERTAUTH-2026-09-16 (certification authority)
  docs/governance/2026-09-30-directional-return-claim-a1-decision.md (A1 = B)
  VS-02D Phase A package + Phase A.1 discovery report
```

---

## 3. A.1 Findings Recap (facts this proposal must obey)

| # | Fact established in A.1 | Consequence for this record |
|---|---|---|
| F1 | Directional robustness has **no** canonical semantics; four coexisting notions exist in other planes (slice-claim type / IC stability statistic / deferred cross-regime claim type / research-only stress checks) | D-R1 must be a Human semantic choice; no transfer from another plane |
| F2 | `regime-sliced-edge-v1` was rejected for six separable reasons (no pass condition, LONG-only, embedded 22 bps, same-dataset, no criterion owner, sha256-only verification) | reuse of the *primitive* is allowed; inheritance of those six properties is forbidden |
| F3 | The only "replication" precedent measures **implementation determinism on the same data** (delta + tolerance 1e-6 bps, exact counts), research-only, `AUTHORITY=NONE` | cannot be adopted as canonical replication semantics, and its tolerance may not be reused |
| F4 | `DatasetIdentity` / `ReplayManifest` / `ResearchRun` / `EvidenceIdentityV1` already express a second dataset / run / evidence as **new instances** | replication needs no new identity namespace |
| F5 | Multiplicity method / family / alpha / p-value source are CLOSED; `VERIFIED` exists only as vocabulary and **no code path produces it** | only the verification *act* is open |
| F6 | PASS semantics = accounting (mapping by status only; `holm_reject` produced but consumed nowhere; fixed by code + tests + CHG-2026-09-018) | D-R3B is closed and must not be reopened |
| F7 | An independent-verification architecture pattern already exists (certification provenance, candidate provenance, qualification / measurement-qualification / production-execution-authorization verifiers; integrity criteria require mechanically recomputed checks) | D-R3A should reuse the pattern, not invent one |
| F8 | Real LOCK contract = FROZEN + FINAL + LOCKED + fingerprint + evaluation_contract; H03 carries a no-unit declaration whose hash only satisfies the mechanical non-empty check | criterion work does not depend on LOCK; the unit question is separate |
| F9 | Qualification / Candidate / Certification conditions are downstream and must not back-define the criteria | cross-decision boundary (section 9) |

---

## 4. D-R1 Proposal — Directional Robustness

```text
STATUS: PROPOSED — NOT YET ADOPTED
proposed semantic direction : PIT Regime Robustness (primary)
                              + Temporal Sub-period Sanity Check (supporting evidence only)
```

### 4.1 Proposed criterion object

```text
the criterion object is ONE DIRECTIONAL EVENT CLAIM
        (a LONG claim, or a SHORT claim, of one research unit / run)
not:   IC, normalized IC, ExecutionTruth, EconomicSample, Certification
```

### 4.2 Proposed method (primitive reuse)

```text
partition      PIT-safe regime labels — reuse `label_regime_from_bars` /
               `annotate_regime_labels` / `RegimeLabelStore` and `filter_events_by_regime`
statistic      reuse the existing directional edge statistic `_edge_stats`
               (net edge in bps + its existing CI construction)
```

```text
EXPLICIT NON-INHERITANCE (must not be carried over from `regime-sliced-edge-v1`):
  x LONG-only scoring
  x the 22 bps Certification bar embedded in a research criterion
  x "same dataset" treated as proof of robustness
  x producer self-attestation
  x sha256-only verification as the sole criterion check
```

### 4.3 Fields requiring explicit Human approval

| Field | Proposed value (to approve / amend / reject) | Status |
|---|---|---|
| criterion object | one directional EVENT claim (LONG or SHORT) | **PROPOSED** |
| partition definition | PIT regime labels at a declared label version + lookback; partitions pre-declared before measurement | **PROPOSED** |
| statistic | existing directional edge statistic (`_edge_stats`) per partition, with its existing CI construction | **PROPOSED** |
| pass condition | **NOT proposed as a value** — see 4.4 | **HUMAN APPROVAL REQUIRED** |
| minimum sample rule | **NOT proposed as a value** — the only existing number is the code measurement floor `n = 10` (`_edge_stats(min_samples=10)`), which governance records as an undocumented default, so it may not be adopted silently | **HUMAN APPROVAL REQUIRED** |
| under-populated partition handling | candidate: the criterion is `NOT_RUN` (never PASS) when a declared partition holds fewer than the approved minimum; alternatives are FAIL or explicit exclusion-with-record | **HUMAN APPROVAL REQUIRED** |
| direction handling | each direction is evaluated by its own claim and its own robustness evidence; LONG and SHORT are never pooled into one robustness verdict (M1-A governs multiplicity, not robustness) | **PROPOSED** |
| verification requirement | independently checked by a verifier separated from the producer (same architecture pattern as D-R3A) | **PROPOSED** |
| artifact requirement | one canonical robustness artifact per claim recording run id, evidence id, direction, regime definition/version, partition identity, partition sample size, statistic, CI, pass/NOT_RUN result, producer, method version, content fingerprint | **PROPOSED** |
| producer owner | minimal application-layer producer; no new identity type, no new namespace | **PROPOSED** |
| consumer | the existing qualification call (`build_qualification_result` via the claim path); no contract change | **PROPOSED** |

### 4.4 Pass condition — candidate semantics only (no value selected here)

```text
CANDIDATE (each requires Human approval; none is adopted or recommended by this document):
  C1  every sufficiently populated partition has net edge > 0
  C2  every sufficiently populated partition has CI lower bound > 0
  C3  sign consistency across sufficiently populated partitions
  C4  an N-of-M rule over sufficiently populated partitions (N and M must be stated)

FORBIDDEN as a pass condition (any of them would change another plane's semantics):
  22 bps, 17 bps, n >= 50, net > 0, or any Certification/Candidate condition
```

### 4.5 Temporal sub-period evidence

```text
PROPOSED:
    primary robustness            = PIT regime robustness
    temporal sub-period analysis  = SUPPORTING EVIDENCE, recorded in the same artifact

Unless the Human approves otherwise:
    temporal sub-period is NOT a separate mandatory Qualification criterion,
    and no new criterion slot may be created for it.
```

### 4.6 What D-R1 does not touch

```text
no Certification threshold change · no 22 bps change · no n >= 50 change ·
no EvidenceIdentity redefinition · no QualificationResult contract change ·
no execution / economic-plane semantics
```

---

## 5. D-R2 Proposal — Replication

```text
STATUS: PROPOSED — NOT YET ADOPTED
proposed semantic direction : Directional Replication Evidence
                              = Temporal Replication + Cross-Market Replication
                              (two evidence DIMENSIONS, one identity model, no new gateway)
```

### 5.1 Proposed dimensions

| Dimension | Proposed definition | Status |
|---|---|---|
| **Temporal Replication** | same symbol · same hypothesis · same measurement contract · same statistical method · a **different, non-overlapping** time window; the primary window and the replication window must be explicitly declared and must not overlap | **PROPOSED** |
| **Cross-Market Replication** | a **different, compatible** symbol / market · same hypothesis · same measurement contract · same statistical method (the order's illustrative form is BTCUSDT -> ETHUSDT; **no concrete symbol is selected here**) | **PROPOSED** |

```text
A+B means: two INDEPENDENT EVIDENCE DIMENSIONS carried by the replication artifact.
A+B does NOT mean: two new identity namespaces, two new binding namespaces,
                   or two automatically added Qualification gates.
```

### 5.2 Boundary between capability and requirement (must be approved explicitly)

```text
Replication CAPABILITY  !=  Qualification REQUIREMENT

This proposal deliberately does NOT decide any of the following; each requires
explicit Human approval:
    whether Temporal PASS AND Cross-Market PASS is required for the criterion to PASS
    whether only one of the two dimensions is required
    whether either dimension may be recorded as supporting evidence only
    how a partially available dimension (for example no second market data yet) is represented
```

### 5.3 Comparison contract — fields requiring explicit Human approval

| Field | Proposed value (to approve / amend / reject) | Status |
|---|---|---|
| comparison metrics | **NOT proposed as a value** — candidates include the claim's own directional edge statistic per dimension, agreement of effect sign, and interval overlap; the set must be approved | **HUMAN APPROVAL REQUIRED** |
| acceptance condition | **NOT proposed as a value** — must be approved (e.g. the replication edge satisfies the same declared criterion, or a declared tolerance-free agreement rule) | **HUMAN APPROVAL REQUIRED** |
| minimum sample | must be approved for the replication population (the measurement floor `n = 10` is an undocumented code default and may not be adopted silently) | **HUMAN APPROVAL REQUIRED** |
| under-populated handling | must be approved (fail-closed candidates: `NOT_RUN`, or explicit exclusion-with-record) | **HUMAN APPROVAL REQUIRED** |
| time-window independence rule | proposed: declared primary window and declared replication window must be non-overlapping, and the replication window must not have been used for any selection, refinement or threshold tuning | **PROPOSED** |
| symbol compatibility rule | must be approved (what makes a second market "compatible": same instrument class, quote currency, interval, and an approved minimum liquidity/coverage bound) | **HUMAN APPROVAL REQUIRED** |
| data-provider rule | must be approved (provider identity, acquisition policy, and whether the same provider is acceptable) | **HUMAN APPROVAL REQUIRED** |

```text
EXPLICITLY NOT ADOPTED: the `delta + tolerance 1e-6 bps` comparison from
`scripts/h_xsec_4h_replication.py`. Phase A.1 established it as an implementation-determinism
precedent on the same data (research-only, AUTHORITY=NONE), not a canonical replication semantic.
```

### 5.4 Identity

```text
NO NEW IDENTITY NAMESPACE.

Replication reuses DatasetIdentity · ReplayManifest · ResearchRun · EvidenceIdentityV1.
Each replication is a NEW INSTANCE of those existing types, never a new namespace,
and never a new binding namespace.
```

### 5.5 Data acquisition (not decided, not performed)

```text
DATA ACQUISITION REQUIRED before any Temporal or Cross-Market replication can run.
The acquisition scope — symbol · interval · window · provider — remains a Human
decision in the later data phase. This phase downloaded nothing and created nothing.
```

### 5.6 What D-R2 does not touch

```text
no new identity namespace · no ReplayManifest authority change ·
no ResearchRun semantic change · no Certification / Candidate condition change ·
no threshold change
```

---

## 6. D-R3A Proposal — Multiplicity Verification

```text
STATUS: PROPOSED — NOT YET ADOPTED
proposed semantic direction : Independent Statistical Verification
```

### 6.1 Proposed act

```text
producer
    |
    v  multiplicity artifact (family, method, m, p-values, correction, rejection vector)
independent verifier            (separate owner from the producer)
    |
    v  mechanical recomputation of the declared values
    |
    v  comparison
    |
VERIFIED

FORBIDDEN: producer self-verification (the same producer, function or actor may not verify itself).
```

### 6.2 Proposed verification surface (to approve / narrow)

```text
family membership · tests_conducted · enumerated_attempt_count · p-values ·
correction method · multiplicity m · adjusted statistics · rejection vector ·
source artifact fingerprint · binding identity

NOTE: this is the proposed verification SURFACE. It must not be expanded into new
governance semantics, and no field may be verified against a value that is not already
declared by the locked contract (statistical contract v2 already declares
multiplicity_m = 2, method HOLM_BONFERRONI, governing plane CLAIM_PLANE).
```

### 6.3 Proposed verification artifact (schema is a proposal until approved)

```text
proposed file       multiplicity_verification.json
proposed content    source multiplicity artifact identity · source fingerprint ·
                    verification method / version · recomputed values ·
                    comparison result · verifier identity · verification timestamp ·
                    outcome VERIFIED / REJECTED

NOT IMPLEMENTED. No schema, type, identity or binding may be created before approval.
```

### 6.4 State transition — and a gap that requires a Human decision

```text
PROPOSED happy path:
    DECLARED  --(independent verification succeeds)-->  VERIFIED

PROPOSED failure path:
    DECLARED  --(verification fails)-->  fail-closed, NOT VERIFIED

GAP (recorded, not resolved): the existing multiplicity status vocabulary is exactly
    NOT_REQUIRED · DECLARED · BLOCKED · COMPUTED · VERIFIED
and it contains no verification-failure state. `BLOCKED` is already defined as
"correction method missing", so reusing it for verification failure would overload an
adopted meaning. This document does not invent a state and does not modify the contract.

=> HUMAN DECISION REQUIRED: how a failed verification is represented, without
   creating a new status vocabulary that conflicts with the existing contract.
```

### 6.5 Existing pattern this reuses

```text
The project already separates "producer declaration" from "independent verification":
    application/certification_provenance.py        verify_certification_provenance
    application/candidate_provenance.py            verify_candidate_provenance_binding
    application/qualification_result_verifier.py   verify_qualification_result(+_reference)
    application/measurement_qualification_verifier.py
    application/production_execution_authorization_verifier.py
and the certification plane refuses to let a criterion PASS on producer attestation
(integrity criteria require mechanically recomputed checks).

PROPOSED: reuse that architecture pattern. Do NOT move Certification semantics into
the multiplicity criterion.
```

### 6.6 What D-R3A does not touch

```text
no Holm method change · no multiplicity m change · no p-value source change ·
no redefinition of Qualification PASS · no new Human Gate · no new identity namespace
```

---

## 7. D-R3B — Existing Decision (closed; not reopened)

```text
STATUS: ADOPTED / NO NEW DECISION REQUIRED
```

```text
Fact      multiplicity PASS means the correction was APPLIED and INDEPENDENTLY VERIFIED
          (accounting), not that the nulls were rejected (significance).
Evidence  code        qualification_result_producer.py:79-86 maps by status only and never
                      reads the rejection vector; `holm_reject` is produced into the H03
                      claim artifact and consumed nowhere in the qualification chain.
          tests       BLOCKED -> FAIL and COMPUTED -> NOT_RUN are asserted; no test in the
                      repository asserts VERIFIED -> PASS.
          governance  CHG-2026-09-018 records exactly that mapping as the authorized
                      RG-05 implementation (Human Gate 2026-09-17).
```

```text
Per Phase A.1 this is NOT put to the Human again. Changing it would be a NEW
Qualification-semantics decision (currently forbidden), not a confirmation.
```

---

## 8. D-R4 — Separate Human Decision

```text
STATUS: SEPARATE HUMAN DECISION — recorded here, NOT mixed into D-R1 / D-R2 / D-R3A
```

```text
Question    Should H03 be formally admitted and LOCKed as a Research Unit (and under which
            classification), or remain historical research evidence?
Facts       real LOCK requires identity_state FROZEN + classification_state FINAL +
            lock_state LOCKED + lock_sha256 / identity_sha256 recomputation + resolvable
            dataset refs + a non-empty evaluation_contract, and carries `human_approval`;
            two real LOCKs exist (BM-EDGE-ROUNDTRIP-1, BM-EDGE-FUTURES-ROUNDTRIP-1,
            classification R2); H03 carries `no_unit_lock.json`, whose own text forbids
            reading its hash as a LOCK, and which the canonical resolver would reject.
Dependency  criterion work does NOT depend on this decision: the qualification producer
            and verifier require only a NON-EMPTY lock hash, which H03 already supplies.
            A real LOCK does change the run/evidence identity lineage (ResearchRun and
            EvidenceIdentityV1 hash `lock_sha256`), so it belongs to the unit-identity slice.
```

---

## 9. Cross-Decision Boundaries

```text
D-R1 does not modify Certification threshold · 22 bps · n >= 50 · EvidenceIdentity
D-R2 does not create a new identity namespace · does not modify ReplayManifest authority ·
     does not modify ResearchRun semantics
D-R3A does not change the Holm method · does not change multiplicity m ·
      does not redefine Qualification PASS · does not create a new Human Gate

No decision here may create: a new Human Gate · a new identity namespace ·
a new binding namespace · a new criterion slot · a new status vocabulary ·
a new threshold

Research Plane  (net_edge_bps · CI · sample statistics)
    !=
Execution Plane (realized net_bps · ExecutionTruth · EconomicSample)

Therefore none of robustness / replication / multiplicity may introduce ExecutionTruth,
EconomicSample, a realized cost, or the 17 bps model as a realized cost.

Candidate · EvidencePackage · Certification · Authority · D7 · C06/C07/C08 · OMS ·
REAL_TRADING_ELIGIBLE are unchanged by this record, and Candidate / Certification
conditions may NOT be back-projected into the definition of robustness / replication /
multiplicity.
```

---

## 10. Decision Table

| Decision | Proposal | Status | Human Approval |
|---|---|---|---|
| D-R1 | PIT regime robustness + temporal supporting evidence | PROPOSED | REQUIRED |
| D-R2 | Temporal + Cross-Market replication dimensions | PROPOSED | REQUIRED |
| D-R3A | Independent statistical verification | PROPOSED | REQUIRED |
| D-R3B | Existing accounting semantics | ADOPTED / NO NEW DECISION | NOT REQUIRED |
| D-R4 | H03 unit / LOCK | SEPARATE HUMAN DECISION | REQUIRED |

```text
Reminder: PROPOSED != ADOPTED. Approval of D-R1 / D-R2 / D-R3A does not by itself
authorize implementation (section 12).
```

---

## 11. Human Approval Checklist

```text
D-R1 — Directional Robustness
[ ] Approve D-R1 semantic direction            (PIT regime robustness as the primary criterion)
[ ] Approve D-R1 pass condition                (choose C1 / C2 / C3 / C4 from §4.4, or state another)
[ ] Approve D-R1 minimum sample rule           (per-partition minimum; no silent adoption of n = 10)
[ ] Approve D-R1 under-populated handling      (NOT_RUN / FAIL / exclusion-with-record)
[ ] Approve D-R1 temporal evidence role        (supporting evidence, NOT a separate criterion)

D-R2 — Replication
[ ] Approve D-R2 Temporal Replication          (same symbol, non-overlapping declared windows)
[ ] Approve D-R2 Cross-Market Replication      (compatible different symbol / market)
[ ] Approve D-R2 comparison metrics            (§5.3 — the metric set)
[ ] Approve D-R2 acceptance condition          (§5.3 — no tolerance value adopted from the h-xsec precedent)
[ ] Approve D-R2 independence rule             (non-overlap + no selection use of the replication window)
[ ] Approve D-R2 data acquisition scope later  (symbol · interval · window · provider — deferred to the data phase)

D-R3A — Multiplicity Verification
[ ] Approve D-R3A independent verification     (verifier separate from producer)
[ ] Approve D-R3A verifier ownership           (which owner performs the act)
[ ] Approve D-R3A verification surface         (§6.2 — the field list)
[ ] Approve D-R3A verification artifact        (§6.3 — schema stays a proposal until approved)
[ ] Approve producer self-verification prohibition
[ ] Decide the verification-failure representation (§6.4 — no legal failure state exists today)

D-R4 — Unit / LOCK
[ ] Record D-R4 separately                     (admit / not admit / later unit; not part of this approval)
```

```text
Approval of any D-R2 dimension does NOT by itself define whether one or both dimensions
are required for the replication criterion to PASS; that requirement is a separate
checklist item and must be stated explicitly by the Human.
```

---

## 12. Post-Approval Next Step

```text
If the Human approves D-R1, D-R2 and D-R3A:

  next slice = VS-02D Phase B — Minimal Criterion Implementation

  but:
    Human Approval != Implementation Authorization.

  Before Phase B may start, it must re-verify:
    READ MASTER CONTEXT
    VERIFY HEAD
    VERIFY WORKTREE
    VERIFY APPROVED DECISIONS (recorded, on disk, attributable)
    VERIFY CONTRACT CHANGES

  If an approved decision requires a contract, governance or ADR change, that
  record must be completed first — Phase B may not silently carry it.

  Phase B may still legitimately end at NOT_QUALIFIED (for example robustness NOT_RUN
  for an under-populated regime partition, or replication NOT_RUN while no second
  dataset is authorized). That is an accepted outcome.
```

---

## 13. STOP Conditions

```text
STOP immediately if this work would require:
  modifying governance semantics without Human approval
  modifying Claim semantics
  modifying Qualification semantics
  modifying a Certification threshold
  creating a new Human Gate
  creating a new identity namespace
  modifying ReplayManifest authority
  modifying D7
  modifying C06 / C07 / C08
  a real order
  downloading a replication dataset (before an approved acquisition scope exists)
  creating synthetic evidence
  treating a PROPOSAL in this document as an adopted decision

Additionally recorded as unresolved (must be answered by the Human, not by Codex):
  the D-R1 pass condition, minimum sample rule and under-populated handling
  the D-R2 comparison metrics, acceptance condition, minimum sample, symbol compatibility
  and data-provider rules, and whether one or both replication dimensions are required
  the D-R3A verifier ownership, verification surface, artifact schema
  and the verification-failure representation
```

---

## Verification (this phase)

```text
allowed verification only; no test, research or network action was performed.

  git diff --check
  git status --short
  git diff -- docs/system-reconstruction/12-vs02d/VS-02D-HUMAN-DECISION-RECORD.md

expected result:
  source / tests / contracts / governance / ADR / CHANGE-LEDGER / data / research artifacts
  / qualification artifacts / claim artifacts / certification artifacts .......... ZERO-DIFF
  Frozen Zone ................................................................. ZERO-DIFF
  this document only ........................................................... added
  pytest / research / Binance .................................................. NOT RUN
```

---

## Final Report (Phase A.2 — superseded by the A.3 section below)

```text
VS-02D Phase A.2 = READY_FOR_HUMAN_APPROVAL

D-R1  = PROPOSED
D-R2  = PROPOSED
D-R3A = PROPOSED
D-R3B = ADOPTED / NO NEW DECISION
D-R4  = SEPARATE HUMAN DECISION

Implementation  = NONE
New Dataset     = NONE
New Artifact    = NONE
Source Changes  = NONE
Frozen Zone     = ZERO-DIFF
Commit          = NOT DONE
Push            = NOT DONE

WAIT FOR HUMAN APPROVAL
```

---

## A.3 — Human Approval / Decision Adoption

> **Type:** adoption record. Records an approval that the Human already gave.
> It implements nothing, authorizes nothing, and creates no artifact.
> **Baseline:** `master` @ `33b8066`, 2026-10-01. Frozen Zone ZERO-DIFF.

### A.3.1 Approval Record

```text
Approval date       2026-10-01   (= the agreed UTC date of this session; see note below)
Approval scope      D-R1 · D-R2 (Temporal + Cross-Market) · D-R3A  semantics only
Approved by         Human (the approving party supplied no personal identity string; none inferred)
Approval identifier NOT ISSUED — the project has no formal approval-id scheme, and none was invented
```

```text
Recorded verbatim from the Human approval:
  D-R1  = APPROVED
  D-R2  = APPROVED          (Option A Temporal Replication + Option B Cross-Market Replication)
  D-R3A = APPROVED
  D-R3B = ADOPTED / NO NEW DECISION
  D-R4  = NOT DECIDED / SEPARATE HUMAN DECISION  -> OPEN

NOT approved by this act (still HUMAN-DECISION-REQUIRED):
  D-R1 pass condition · D-R1 minimum sample · D-R1 under-populated handling
  D-R2 comparison metrics · D-R2 acceptance condition · D-R2 minimum sample ·
  D-R2 under-populated handling · D-R2 symbol-compatibility rule · D-R2 provider rule ·
  D-R2 whether one or both dimensions are required for PASS
  D-R3A verifier ownership · D-R3A final verification schema · D-R3A verification-failure representation
```

### A.3.2 Approved Decision Matrix

| Decision | Status | Adopted semantic |
|---|---|---|
| D-R1 | **ADOPTED** | PIT Regime Robustness + temporal supporting evidence |
| D-R2 | **ADOPTED** | Temporal Replication + Cross-Market Replication |
| D-R3A | **ADOPTED** | Independent multiplicity verification |
| D-R3B | **ADOPTED** | Existing accounting semantics |
| D-R4 | **OPEN** | H03 unit / LOCK |

```text
Adopted D-R1 boundaries (exactly this, nothing more):
  primary criterion .... PIT Regime Robustness
  criterion object ..... ONE directional EVENT claim; LONG or SHORT independently
  method ............... existing PIT-safe regime-labeling primitives
                         + the existing directional edge statistic
  temporal sub-period .. SUPPORTING EVIDENCE — NOT a separate mandatory criterion

  NOT adopted / NOT extended into: a Certification criterion, an Economic criterion,
  an ExecutionTruth criterion, or a new Qualification Gate.

Adopted D-R2 boundaries:
  Replication Evidence = Temporal Replication + Cross-Market Replication
  these are EVIDENCE DIMENSIONS — not new identity namespaces, not new binding
  namespaces, and not automatically-added Qualification gates.
  Temporal: same symbol · same hypothesis · same measurement contract ·
            same statistical method · a different, non-overlapping time window that
            must not have been used for selection / refinement / threshold tuning.
  Cross-Market: a different, compatible symbol / market · same hypothesis ·
            same measurement contract · same statistical method.
            NO concrete symbol was selected by this act.

Adopted D-R3A boundaries:
  multiplicity producer -> independent verifier -> mechanical recomputation ->
  comparison -> VERIFIED, with producer self-verification FORBIDDEN.
  The verification PRINCIPLE is adopted; the verification surface listed in the A.2
  proposal is adopted only as the principle's scope, NOT as an immutable contract,
  because the A.2 record marked those fields as to-approve and the Human did not
  approve them item by item.
```

### A.3.3 Unresolved Decision Matrix (HUMAN-DECISION-REQUIRED)

```text
D-R1
  - pass condition
  - minimum sample
  - under-populated partition handling

D-R2
  - comparison metrics
  - acceptance condition
  - minimum sample
  - under-populated handling
  - symbol compatibility rule
  - provider rule
  - whether one or both replication dimensions are required for PASS

D-R3A
  - verifier ownership
  - final verification schema / artifact detail
  - verification-failure representation
    (the current status vocabulary NOT_REQUIRED · DECLARED · BLOCKED · COMPUTED · VERIFIED
     contains no legal verification-failure state; `BLOCKED` is already defined as
     "correction method missing" and must not be overloaded. No new state was invented.)

D-R4
  - H03 unit admission / LOCK and its classification
```

```text
Adopting the semantic direction does NOT convert the remaining parameters into
engineering discretion. They remain Human-owned and must not be defaulted, inferred,
or set to the code measurement floor (`n = 10`).
```

### A.3.4 Implementation Authorization

```text
Human Approval  !=  Implementation Authorization

completed by this act ........ semantic decision adoption only
NOT authorized ............... Phase B implementation · dataset acquisition ·
                               criterion production · artifact creation ·
                               qualification integration
NOT modified ................. Qualification producer/semantics · Claim semantics ·
                               Certification semantics · multiplicity semantics ·
                               ResearchEvidence · DatasetIdentity · ReplayManifest ·
                               ResearchRun · EvidenceIdentityV1 · thresholds
                               (22 bps / 17 bps / n >= 50 / net > 0) · D7 ·
                               C06 / C07 / C08 · OMS · Frozen Zone
```

### A.3.5 Master Context Reconciliation

```text
Master Context (docs/system-reconstruction/00-project-master/SIGFORGE-PROJECT-MASTER-CONTEXT.md)
  Last verified HEAD ... 1c2b07b      Last verified date ... 2026-09-30
  current HEAD .......... 33b8066
  classification per its own §1/§2 label set = MASTER-CONTEXT-STALE
     (ordinary navigation facts are older than the latest verified facts; no substantive
      conflict with adopted governance, contracts or HEAD was found)
  superseded rows observed (navigation only):
     "Directional Return Claim ... real-data verified (LONG NOT_CLAIMED / SHORT FALSIFIED)"
        -> superseded by VS-02C (LONG CLAIMED / SHORT NOT_CLAIMED)
     "R1 / R2 remain DEFERRED"
        -> unchanged in substance; now superseded by the adoption recorded here
     "H03 canonical contract / identity / LOCK lineage remains unresolved"
        -> H03 statistical contract v2 is LOCKED; unit/LOCK remains open (D-R4 = OPEN)
     "Next Authorized Action = HUMAN DECISION"
        -> satisfied by this record; next authorized action becomes read-only reconciliation
  Master Context was NOT modified in this phase: the Phase A.3 write boundary allows
  docs/system-reconstruction/12-vs02d/ only, and a Master Context refresh is its own slice.
  MASTER CONTEXT REFRESH = REQUIRED / NOT DONE (out of boundary, recorded here).
```

### A.3.6 Governance Record Follow-Up (not performed in this phase)

```text
Read-only finding — the project's existing record mechanism for an adopted Human
decision is a governance decision artifact under `docs/governance/` plus an
append-only CHANGE-LEDGER row (precedent: HG-A1-DIRECTIONAL-CLAIM-2026-09-30 ->
docs/governance/2026-09-30-directional-return-claim-a1-decision.md + CHG-2026-09-070;
the same record notes that a decision with no governance artifact or ledger row
"could not be treated as adopted" by the project's navigation documents).

Therefore, before any implementation authorization:
  GOVERNANCE DECISION ARTIFACT + CHANGE-LEDGER ROW = REQUIRED

Not created in Phase A.3 because:
  - this phase's write boundary is docs/system-reconstruction/12-vs02d/ (§1), and
  - the phase's verification requires CHANGE-LEDGER = ZERO-DIFF (§25).

Consequence recorded honestly: the approvals are ADOPTED and recorded here, but the
governance-plane materialization of these decisions is still outstanding.
```

### A.3.7 Verification of This Phase

```text
git diff --check ......................................... clean
source / tests / contracts / governance semantics / ADR / CHANGE-LEDGER / data /
research artifacts / qualification artifacts ............ ZERO-DIFF
Frozen Zone .............................................. ZERO-DIFF
modified in this phase ................................... this document only
pytest / Binance / research / replication / criterion producer / qualification ... NOT RUN
```

### A.3.8 Next Authorized Action

```text
NEXT AUTHORIZED ACTION = VS-02D Phase B — READ-ONLY RECONCILIATION
NOT: IMPLEMENT

Phase B must first re-verify, read-only:
  MASTER CONTEXT · HEAD · WORKTREE · the adopted decision record ·
  relevant contracts · governance / ADR · the unresolved parameter matrix (A.3.3)

If any parameter still lacks a Human decision, Phase B must keep auditing read-only
or STOP — it must not guess, default, or use the code measurement floor.
```

### A.3.9 Phase A.3 Final Report

```text
VS-02D Phase A.3 = HUMAN APPROVAL RECORDED

D-R1  = ADOPTED
D-R2  = ADOPTED   +-- Temporal Replication      = ADOPTED
                  +-- Cross-Market Replication  = ADOPTED
D-R3A = ADOPTED
D-R3B = ADOPTED / NO NEW DECISION
D-R4  = OPEN / SEPARATE HUMAN DECISION

Unresolved : D-R1 parameters · D-R2 parameters ·
             D-R3A verifier ownership / schema / failure representation · D-R4
Implementation : NONE · NOT AUTHORIZED
Data / Artifacts : New Dataset = NONE · New Research Artifact = NONE · Replication Data = NONE
Boundary : Source / Tests / Contracts / Governance / ADR / CHANGE-LEDGER / Frozen Zone = ZERO-DIFF
           Real Orders = ZERO
Git : Commit = DOC-ONLY COMMIT REQUIRED (governance-plane records are still outstanding)
      Push = NOT DONE
```
