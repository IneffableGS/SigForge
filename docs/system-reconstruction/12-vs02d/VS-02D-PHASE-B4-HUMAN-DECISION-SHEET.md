# VS-02D Phase B.4 — Human Decision Sheet

> **STATUS: READY FOR HUMAN COMPLETION. 14 PARAMETERS — ALL `OPEN`.**
> This sheet decides nothing. Every `Recommended Decision-Support Position` is
> **NOT ADOPTED · NOT GOVERNANCE · NOT IMPLEMENTATION AUTHORIZATION**.
> **Type:** read-only preparation. No source, test, contract, governance, ADR,
> CHANGE-LEDGER, config, data, H03 LOCK or Frozen Zone change; no commit; no push;
> no new calibration, no data acquisition, no qualification/certification run.
> **Baseline:** `master` @ `33b8066`, 2026-10-01. Frozen Zone ZERO-DIFF.
> **Inputs:** B.2 decision package · B.3 parameter calibration · the two B.2 drafts ·
> H03 statistical contract v2 and real H03 artifacts (read-only).

---

## How to use this sheet

```text
for each of the 14 parameters:
  1. read Current Status / What this decision means / Calibration Evidence
  2. compare the Candidate options (evidence · trade-off · H03 impact · risk)
  3. read the Recommended Decision-Support Position — it is decision SUPPORT only
  4. tick exactly one box in HUMAN DECISION, or tick KEEP OPEN
  5. write the Human Rationale in the rationale block

nothing in this sheet becomes binding until the Human ticks a box AND the decision is
recorded through the governance process (B.2 §6). Implementation remains NOT AUTHORIZED.
```

---

## Human Decisions Recorded — 2026-10-01 (materialized)

> The Human Owner recorded all 14 decisions on 2026-10-01. They are materialized in
> `docs/governance/2026-10-01-vs02d-qualification-criteria-decision.md`
> (`DEC-VS02D-QUAL-CRITERIA-2026-10-01`, Change Ledger `CHG-2026-09-071`).
> The blank checkboxes in the parameter sections below are the pre-decision form and are
> superseded by this table. **Implementation remains NOT AUTHORIZED.**

| Parameter | Recorded Human Decision | Recorded rationale (Human-stated intent) |
|---|---|---|
| R1-1 | **net edge > 0 AND CI lower bound > 0** for every sufficiently populated PIT regime partition (existing edge statistic / CI contract) | a plain positive edge is not enough evidence of robustness; requiring the interval's lower bound to clear zero prevents an unstable positive mean from being read as robustness |
| R1-2 | **per-partition minimum sample n >= 10** | 10 keeps the current run's single partition evaluable without importing the Certification plane's n >= 50; the two planes are not to be conflated |
| R1-3 | **under-populated (n < 10) => robustness criterion NOT_RUN** | an unmeasured partition must not be reported as FAIL and must not be silently dropped; the honest state is "not tested" |
| R2-1 | **Temporal Replication only**, same strategy / symbol / interval + a separately declared non-overlapping window; **NO DATA ACQUISITION** | decide the dimension now; the concrete window must come from an already-declared scope, never an invented date |
| R2-2 | **canonical directional edge statistic + sign agreement** | same canonical statistic is comparable across samples; the sign adds a directional statement without inventing new metrics |
| R2-3 | **same sign** (primary > 0 AND replication > 0), existing direction semantics | a direction-preservation rule is the most interpretable acceptance statement; no arbitrary delta, deviation or interval rule is introduced |
| R2-4 | Temporal **10** · Cross-Market **NOT APPLICABLE** | mirrors R1-2's scale and follows directly from R2-1 = Temporal only |
| R2-5 | under-populated Temporal **NOT_RUN** · Cross-Market **NOT_RUN / NOT_APPLICABLE** | no FAIL, no silent exclusion, no vacuous PASS |
| R2-6 | **spot <-> spot AND same quote asset** only | enough to fix the instrument class without introducing a new canonical liquidity semantics |
| R2-7 | **provider identity binding = YES · same provider = NO · same venue = NO** | replication evidence must be auditable as to its provider, but requiring one provider would tie replication to a single venue |
| R2-8 | **Temporal only** | the criterion is defined by the dimension the project can actually measure; the unmeasured dimension must not be implied |
| R3-1 | **`application/qualification_result_verifier.py`** as the independent verification owner (producer != verifier) | it is the only plane-matched existing verifier already consuming the artifact that holds the criterion |
| R3-2 | reuse the **existing provenance / binding shape** (+ source ref, sha256, recomputed values, comparison outcome, verifier identity, timestamp) | keeps the verification auditable without creating any new identity, binding or namespace |
| R3-3 | failure is recorded **inside the verification artifact outcome**; `MULTIPLICITY_STATUSES` unchanged | gives the failure a place to live without touching adopted vocabulary or overloading `BLOCKED` |

```text
recorded structural consequences (binding on any future reporting)
  H03 Robustness  = NOT_RUN / NOT_PROVEN   (current run: LONG 14 / SHORT 14, all `ranging`,
                                            regime partition count = 1)
  Cross-Market    = NOT_RUN                (no ETH artifact, no acquisition, no portability claim)

recorded gap
  R2-1 temporal acquisition scope cannot be materialized without a new human data-scope decision
```

---

## Baseline facts (verification of this phase)

```text
HEAD ................ 33b8066   branch master
tracked WIP ......... 20 files modified (+882 / -38, pre-existing; untouched)
staged WIP .......... 0
Frozen Zone ......... ZERO-DIFF
H03 LOCK ............ READ-ONLY INPUT (statistical contract v2 c3dbf40d…, unmodified)
14 parameters ....... OPEN
D-R4 ................ OPEN / separate
Governance .......... NOT MATERIALIZED
Implementation ...... NOT AUTHORIZED
Commit / Push ....... NOT DONE / NOT DONE
```

---

## H03 STRUCTURAL WARNING

> **Read this before answering R1-1, R1-2 or R1-3.**

```text
current H03 run (data/foundation_runs/vs02c-h03-foundation)
  LONG  n = 14
  SHORT n = 14
  PIT regime label of every event (both directions) = ranging
  partition count = 1
  usable regime partitions for a robustness test = 1

therefore:
  * the current H03 run CANNOT independently demonstrate cross-regime robustness
  * any N-of-M rule with M >= 2 is inapplicable (rule_applicable = false for 1/2, 2/3, 3/4, 4/5)
  * at a per-partition floor of 15 or more, the single partition is under-populated and the
    outcome is decided entirely by R1-3
```

```text
CRITICAL
  choosing R1-1 / R1-2 / R1-3
      !=
  demonstrating that H03 already has regime robustness

A permissive choice (for example low floor + edge>0) can make the criterion evaluable on this
run, but the run still has one regime partition, so the criterion carries no within-run
cross-regime information. This is a property of the current window, not of the hypothesis.
```

---

## Decision Type legend

```text
EMPIRICAL       the choice can be informed by real measurements (this phase's calibration or
                existing real artifacts); the calibration is CALIBRATION ONLY, not canonical evidence
ARCHITECTURAL   the choice follows from existing code / contract / plane structure rather than data
DESIGN          the choice is a research-design / governance value judgment that no data settles
UNKNOWN         the choice is not identifiable from available data
```

```text
all calibration numbers below are quoted from
  docs/system-reconstruction/12-vs02d/VS-02D-PHASE-B3-PARAMETER-CALIBRATION.md
  scripts/research_calibration/h03_parameter_calibration_results.json
and remain CALIBRATION ONLY — NOT CANONICAL EVIDENCE — NOT QUALIFICATION INPUT.
```

---

## R1-1 — Robustness Pass Condition

**Decision Type:** EMPIRICAL

### Current Status

```text
OPEN
```

### What this decision means

```text
What must be true, across the declared PIT regime partitions of one directional EVENT claim
population, for the `robustness` criterion to PASS. This is the criterion's verdict rule and,
because the qualification producer maps a wired artifact to PASS on existence + sha256 alone,
it is also what the wiring step would assert.
```

### Calibration Evidence

```text
(B.3 §5; CALIBRATION ONLY — NOT CANONICAL)
H03 has exactly ONE regime partition per direction (all 14 LONG and 14 SHORT events = `ranging`)
single-partition statistic, cost 17 bps, 1.96 x SE
  LONG   edge 88.741 bps · std 195.057 · n 14 · SE 52.13 -> CI low ≈ -13.4
  SHORT  edge  -7.251 bps · std  70.654 · n 14 · SE 18.88 -> CI low ≈ -44.3
sign-permutation null (1000 reps, floors 5 and 10)
  condition A (edge > 0)  FPR ≈ 0.18-0.37
  condition B (CI-low > 0) FPR ≈ 0.002-0.011
partition-permutation null: FPR_A = 1.00 for LONG — i.e. with one partition, condition A is not
a test at all (it restates the claim statistic)
```

### Candidate A

```text
net edge > 0 in every sufficiently populated partition
```
```text
Evidence:  EMPIRICALLY SUPPORTED (MEDIUM · REAL DATA + CALIBRATION EXPERIMENT)
Trade-off: most permissive of the evaluated rules; FPR ≈ 0.18-0.37 under the sign null
H03 impact: LONG PASS · SHORT FAIL
Risk:      with a single partition it degenerates into the claim's own statistic and adds no
           independent information; it can pass while carrying no cross-regime content
```

### Candidate B

```text
CI lower bound > 0 in every sufficiently populated partition
```
```text
Evidence:  EMPIRICALLY SUPPORTED (MEDIUM · REAL DATA + CALIBRATION EXPERIMENT)
Trade-off: materially stricter; FPR ≈ 0.002-0.011 under the sign null
H03 impact: LONG FAIL · SHORT FAIL (LONG CI low ≈ -13.4)
Risk:      at n = 14 per partition the interval is wide, so the rule is hard to satisfy at this
           run's scale and may be unattainable rather than informative
```

### Candidate C

```text
sign consistency   (identical to Candidate A for a directional claim — recorded as a finding)
```
```text
Evidence:  EMPIRICALLY SUPPORTED (MEDIUM) — A and C coincide on this data
Trade-off: none relative to A for a single-direction claim
H03 impact: identical to A
Risk:      presents an illusion of a distinct option where none exists for this claim type
```

### Candidate D

```text
N-of-M over sufficiently populated partitions (N and M stated by the Human)
```
```text
Evidence:  DESIGN CHOICE (LOW) — no N-of-M rule is adopted anywhere in the repository
Trade-off: tolerates one weak partition; requires stating what happens when fewer than M
           partitions are eligible
H03 impact: INAPPLICABLE today (one partition) unless the rule defines the single-partition case
Risk:      without that clause the rule silently becomes "not applicable" and the criterion can
           never resolve
```

### Recommended Decision-Support Position

```text
NOT ADOPTED · NOT GOVERNANCE · NOT IMPLEMENTATION AUTHORIZATION

Decision support only: Candidate A is the only family under which the current H03 run can be
evaluated at all, and Candidate B is the only family with a materially conservative null
behaviour. Neither is proposed as the answer; the Human decides.
```

### HUMAN DECISION

```text
[ ] A
[ ] B
[ ] C
[ ] D   (state N and M, and the single-partition clause)
[ ] KEEP OPEN
```

### Human Rationale

```text
...
```

---

## R2-6 — Symbol Compatibility

**Decision Type:** UNKNOWN

### Current Status

```text
OPEN
```

### What this decision means

```text
What makes a second market admissible as a replication market: spot vs spot · same quote asset ·
same venue · same market type · same liquidity class · another stated criterion — and, implicitly,
whether the criterion is meant to demonstrate strategy portability or market-specific replication.
```

### Calibration Evidence

```text
(B.3 §6.5)
only BTCUSDT and ETHUSDT exist locally, both spot USDT-quoted from one provider
=> the candidate rules are NOT distinguishable from available data; any choice is a governance
   value judgment, not an empirical finding
```

### Candidate A

```text
spot vs spot + same quote asset
```
```text
Evidence:  UNKNOWN (NONE · no local discrimination possible)
Trade-off: simple and auditable; leaves venue / microstructure unconstrained
H03 impact: n/a today
Risk:      a different venue's microstructure could explain a delta that the rule would attribute
           to the strategy
```

### Candidate B

```text
same venue + same market type
```
```text
Evidence:  UNKNOWN (NONE)
Trade-off: tightest control; confounds portability with venue-specific effects
H03 impact: n/a today
Risk:      tests venue-specificity rather than portability — a different research question
```

### Candidate C

```text
same liquidity class (with a stated bound)
```
```text
Evidence:  UNKNOWN (NONE · no liquidity series was analysed)
Trade-off: matches execution conditions; requires defining and measuring a liquidity class
H03 impact: n/a today
Risk:      introduces a new measurable concept — if it needs new canonical semantics, that is a STOP
```

### Recommended Decision-Support Position

```text
NOT ADOPTED · NOT GOVERNANCE · NOT IMPLEMENTATION AUTHORIZATION

Decision support only: the question the rule must answer ("portability" or "market-specific
replication") determines the rule; the data cannot choose it.
```

### HUMAN DECISION

```text
[ ] A   [ ] B   [ ] C   [ ] another rule (state it)   [ ] KEEP OPEN

the rule is intended to demonstrate:  [ ] strategy portability   [ ] market-specific replication
```

### Human Rationale

```text
...
```

---

## R2-7 — Provider Rule

**Decision Type:** UNKNOWN

### Current Status

```text
OPEN
```

### What this decision means

```text
Whether the replication data must come from the same provider, the same venue, or any provider,
and whether the provider identity must be bound into the replication evidence.
```

### Calibration Evidence

```text
(B.3 §6.5)
the local dataset uses a single provider only; "same provider required?" cannot be tested
Binance was NOT promoted to a mandatory provider
```

### Candidate A

```text
same provider required
```
```text
Evidence:  UNKNOWN (NONE)
Trade-off: removes provider-induced differences
H03 impact: n/a today
Risk:      may exclude the only affordable replication source; ties replication to one venue
```

### Candidate B

```text
provider-agnostic
```
```text
Evidence:  UNKNOWN (NONE)
Trade-off: maximises available sources
H03 impact: n/a today
Risk:      silently mixes microstructure regimes, weakening the replication claim
```

### Candidate C

```text
provider identity binding required (provider recorded and bound to the evidence)
```
```text
Evidence:  ARCHITECTURALLY SUPPORTED (MEDIUM · EXISTING CODE) — ReplayManifest already records
           provider_id and clock semantics
Trade-off: makes the provider auditable without demanding sameness
H03 impact: n/a today
Risk:      adds a binding requirement whose canonical form must be the existing one; a NEW binding
           object would be a STOP
```

### Recommended Decision-Support Position

```text
NOT ADOPTED · NOT GOVERNANCE · NOT IMPLEMENTATION AUTHORIZATION

Decision support only: recording the provider is already supported by existing machinery, while
"must be the same provider" is a stronger claim the local data cannot support or refute.
```

### HUMAN DECISION

```text
same provider       [ ] YES  [ ] NO
same venue          [ ] YES  [ ] NO
provider binding    [ ] YES  [ ] NO
additional rule     ______________________________________
[ ] KEEP OPEN
```

### Human Rationale

```text
...
```

---

## R2-8 — Temporal / Cross-Market Composition  (highlighted decision)

**Decision Type:** DESIGN

> This is a **Research Design / Governance decision**, not a statistical optimisation.
> B.3 supplies trade-off evidence only; it does not and cannot choose the composition.

### Current Status

```text
OPEN
```

### What this decision means

```text
How the two adopted replication dimensions combine into the single `replication` criterion, which
`QUALIFICATION_CRITERIA` holds as one slot: Temporal only · Cross-Market only · AND · OR.
```

### Calibration Evidence

```text
(B.3 §6.3, §6.5; CALIBRATION ONLY)
cross-market deltas exceed temporal deltas (median 44.4 vs 30.0 bps; p90 102.1 vs 97.7)
acceptance at |delta| <= 10 bps: cross-market 0.09 vs temporal 0.21
=> the two dimensions are NOT interchangeable in difficulty
```

### Candidate A

```text
Temporal only
```
```text
Evidence:  DESIGN CHOICE (LOW) + EMPIRICAL support for its behaviour (MEDIUM)
Trade-off: cheapest; same symbol and contract, so it isolates time stability
H03 impact: n/a today (no second window authorized)
Risk:      does not test a different market at all
```

### Candidate B

```text
Cross-Market only
```
```text
Evidence:  DESIGN CHOICE (LOW) + EMPIRICAL support (MEDIUM)
Trade-off: strongest external-validity statement; also the least attainable by measurement
H03 impact: n/a today (no second symbol authorized)
Risk:      requires the undecided compatibility (R2-6) and provider (R2-7) rules
```

### Candidate C

```text
Temporal AND Cross-Market
```
```text
Evidence:  DESIGN CHOICE (LOW) — empirically the harder composition
Trade-off: strictest; both dimensions must clear their own acceptance
H03 impact: n/a today
Risk:      AND of two small-sample tests makes NOT_RUN/FAIL the overwhelmingly likely outcome at this
           scale, so the criterion may become permanently unattainable rather than informative
```

### Candidate D

```text
Temporal OR Cross-Market
```
```text
Evidence:  DESIGN CHOICE (LOW) — empirically the easier composition
Trade-off: maximises attainability
H03 impact: n/a today
Risk:      a single easy dimension can carry the criterion, so "replication" stops meaning what a
           reader would assume
```

### Recommended Decision-Support Position

```text
NOT ADOPTED · NOT GOVERNANCE · NOT IMPLEMENTATION AUTHORIZATION

Decision support only: AND is materially harder and OR materially easier than any single dimension;
the choice defines what the word "replication" asserts for this project. The Human decides.
```

### HUMAN DECISION

```text
[ ] A  Temporal only
[ ] B  Cross-Market only
[ ] C  Temporal AND Cross-Market
[ ] D  Temporal OR Cross-Market
[ ] KEEP OPEN
```

### Human Rationale

```text
...
```

---

## R3A — why these three decisions are not statistical

```text
R3-1 = ownership          who performs the independent verification
R3-2 = verification schema what the verification record contains, and which of its fields are
                           canonical contract vs artifact metadata
R3-3 = failure representation how a failed verification is expressed at all

their basis is existing architecture, auditability and plane ownership — not experiment data.
B.3 §7 mapped the five existing verifier owners and confirmed that none is commissioned for
multiplicity, that a NEW owner would be a STOP, and that the status vocabulary has no legal
failure state.
```

---

## R3-1 — Verifier Ownership

**Decision Type:** ARCHITECTURAL

### Current Status

```text
OPEN
```

### What this decision means

```text
Which existing application-boundary owner performs the independent multiplicity verification
(producer self-verification is already forbidden by the adopted D-R3A direction).
```

### Calibration Evidence

```text
(B.3 §7; architecture analysis, no statistics)
  certification_provenance.py      Certification trust root — plane mismatch (Certification)
  candidate_provenance.py          Candidate plane — sits above Qualification
  qualification_result_verifier.py Qualification plane — the artifact that consumes the criterion
  measurement_qualification_verifier.py  measurement-only qualification subtype
  production_execution_authorization_verifier.py  Execution plane — forbidden here
none of the five is commissioned for multiplicity; no governance text assigns one
```

### Candidate A

```text
application/qualification_result_verifier.py
```
```text
Evidence:  ARCHITECTURALLY SUPPORTED (MEDIUM) — same plane as the criterion consumer
Trade-off: reuses an existing verification owner without crossing planes
H03 impact: no verifier exists today, so multiplicity stays NOT_RUN
Risk:      enlarges the qualification verifier's responsibility; must stay bounded to verification
```

### Candidate B

```text
application/certification_provenance.py or candidate_provenance.py
```
```text
Evidence:  ARCHITECTURALLY SUPPORTED (LOW) — plane mismatch
Trade-off: reuses the "single trust root" pattern
H03 impact: unchanged
Risk:      imports Certification/Candidate semantics into a claim-plane criterion (explicitly
           forbidden by the A1 decision's plane separation)
```

### Candidate C

```text
a NEW owner
```
```text
Evidence:  NONE
Trade-off: clean separation
H03 impact: unchanged
Risk:      STOP — a new owner may constitute a new architecture/governance decision and cannot be
           created inside this slice
```

### Recommended Decision-Support Position

```text
NOT ADOPTED · NOT GOVERNANCE · NOT IMPLEMENTATION AUTHORIZATION

Decision support only: the qualification verifier is the only plane-matched existing owner; the
other candidates re-use the pattern at the cost of plane mixing. No owner was selected.
```

### HUMAN DECISION

```text
[ ] A  qualification_result_verifier.py
[ ] B  certification_provenance.py / candidate_provenance.py
[ ] C  measurement_qualification_verifier.py
[ ] D  a NEW owner  -> STOP (separate architecture/governance decision required)
[ ] KEEP OPEN
```

### Human Rationale

```text
...
```

---

## R3-2 — Verification Schema

**Decision Type:** ARCHITECTURAL

### Current Status

```text
OPEN
```

### What this decision means

```text
The content of the verification record and the split between canonical fields and artifact
metadata. A new canonical identity is a STOP; no new identity, binding or namespace is permitted.
```

### Calibration Evidence

```text
(B.3 §7; architecture analysis)
existing verification/provenance artifacts already carry: an artifact reference + sha256,
a recomputed fingerprint, binding references (unit / hypothesis / evaluation contract),
and a verdict with reasons
the multiplicity record already carries: directions, tests_conducted, enumerated_attempt_count,
p_values, correction_method, correction_required, holm_reject, multiplicity_status
```

### Candidate A

```text
reuse the existing provenance/binding shape: source artifact ref + sha256 · recomputed values ·
comparison outcome · verifier identity · timestamp, with no new canonical identity
```
```text
Evidence:  ARCHITECTURALLY SUPPORTED (MEDIUM · EXISTING CONTRACT)
Trade-off: minimal new surface; consistent with existing verifiers
H03 impact: none until a verifier exists
Risk:      assumes the existing shapes suffice; if they do not, extending the contract is a STOP
```

### Candidate B

```text
the same plus an explicit outcome field on the record (for example an outcome enumeration)
```
```text
Evidence:  ARCHITECTURALLY SUPPORTED (LOW) — would be a new schema surface
Trade-off: gives the failure path somewhere to live (see R3-3)
H03 impact: none until a verifier exists
Risk:      an enumeration is close to a new status vocabulary; it must not shadow
           MULTIPLICITY_STATUSES
```

### Candidate C

```text
another schema (state it)
```
```text
Evidence:  UNKNOWN
Trade-off: —
H03 impact: —
Risk:      a new canonical identity or binding would be a STOP
```

### Recommended Decision-Support Position

```text
NOT ADOPTED · NOT GOVERNANCE · NOT IMPLEMENTATION AUTHORIZATION

Decision support only: candidate A stays inside existing shapes; candidate B is the only place a
failure outcome could be recorded without touching the status vocabulary — which R3-3 must decide.
```

### HUMAN DECISION

```text
[ ] A   [ ] B   [ ] C (state it)   [ ] KEEP OPEN

canonical fields:   ________________________________________
artifact metadata:  ________________________________________
new canonical identity = NO  (required; YES would be a STOP)
```

### Human Rationale

```text
...
```

---

## R3-3 — Verification Failure Representation

**Decision Type:** ARCHITECTURAL

### Current Status

```text
OPEN
```

### What this decision means

```text
How a failed, unavailable or mismatched verification is expressed, given that the legal vocabulary
is exactly NOT_REQUIRED · DECLARED · BLOCKED · COMPUTED · VERIFIED and BLOCKED already means
"correction method missing".
```

### Calibration Evidence

```text
(B.3 §7.1; vocabulary analysis)
recomputation matches            -> only VERIFIED conveys success; nothing produces it today
recomputation differs            -> no legal state
verifier unavailable             -> no legal state; the criterion stays NOT_RUN
input artifact missing           -> NOT_RUN (matches the existing producer rule)
input artifact tampered          -> for a supplied criterion artifact the qualification producer
                                    yields FAIL on sha256 mismatch; under a multiplicity governance
                                    object the status mapping dominates and FAIL is not reachable
=> a genuine GOVERNANCE GAP for "verification failed"; no new status was created
```

### Candidate A

```text
verification does not reach VERIFIED; the criterion simply stays NOT_RUN
```
```text
Evidence:  ARCHITECTURALLY SUPPORTED (MEDIUM · EXISTING CODE)
Trade-off: needs no vocabulary change and is fail-closed by construction
H03 impact: multiplicity NOT_RUN
Risk:      the reason for the failure is not recorded anywhere canonical
```

### Candidate B

```text
the failure is recorded inside the verification artifact's outcome, leaving MULTIPLICITY_STATUSES
untouched
```
```text
Evidence:  ARCHITECTURALLY SUPPORTED (MEDIUM) — depends on R3-2's schema choice
Trade-off: auditable failure without touching adopted vocabulary
H03 impact: multiplicity NOT_RUN
Risk:      without R3-2's outcome field the failure remains un-auditable
```

### Candidate C

```text
other (state it)
```
```text
Evidence:  UNKNOWN
Trade-off: —
H03 impact: —
Risk:      adding FAILED / REJECTED / NOT_VERIFIED or reinterpreting BLOCKED is FORBIDDEN
```

### Recommended Decision-Support Position

```text
NOT ADOPTED · NOT GOVERNANCE · NOT IMPLEMENTATION AUTHORIZATION

Decision support only: A is the minimum-change option; B is the auditability option. Both leave the
status vocabulary untouched, which is the binding constraint.
```

### HUMAN DECISION

```text
[ ] A  stay NOT_RUN
[ ] B  artifact-level outcome (requires R3-2 to include the outcome field)
[ ] C  other (state it)
[ ] KEEP OPEN
```

### Human Rationale

```text
...
```

---

## Final Decision Table

| Parameter | Candidate | Evidence | Human Decision |
|---|---|---|---|
| R1-1 | A edge>0 · B CI-low>0 · C sign consistency · D N-of-M | EMPIRICAL (B.3 §5) | **DECIDED — edge > 0 AND CI lower bound > 0** |
| R1-2 | 5 · 10 · 15+ | EMPIRICAL (B.3 §5.2) | **DECIDED — n >= 10 per partition** |
| R1-3 | NOT_RUN · FAIL · EXCLUSION_WITH_RECORD | DESIGN + ARCHITECTURAL | **DECIDED — NOT_RUN** |
| R2-1 | Temporal · Cross-Market · NO ACQUISITION | DESIGN | **DECIDED — Temporal only; NO DATA ACQUISITION; concrete window scope NOT MATERIALIZED (see recorded gap)** |
| R2-2 | edge · edge+sign · edge+dispersion+CI | EMPIRICAL (B.3 §6.4) | **DECIDED — edge statistic + sign agreement** |
| R2-3 | same sign · absolute delta · CI overlap · relative | EMPIRICAL (B.3 §6.3) | **DECIDED — same sign** |
| R2-4 | 5 · 10 · 15 · 20 | EMPIRICAL (B.3 §6.2) | **DECIDED — Temporal 10 · Cross-Market NOT APPLICABLE** |
| R2-5 | NOT_RUN · FAIL · EXCLUSION_WITH_RECORD | DESIGN + ARCHITECTURAL | **DECIDED — Temporal NOT_RUN · Cross-Market NOT_RUN / NOT_APPLICABLE** |
| R2-6 | spot↔spot · same quote · same venue · market type · liquidity class | UNKNOWN | **DECIDED — spot↔spot + same quote asset only** |
| R2-7 | same provider · provider-agnostic · provider identity binding | UNKNOWN (binding: ARCHITECTURAL) | **DECIDED — binding YES · same provider NO · same venue NO** |
| R2-8 | Temporal only · Cross-Market only · AND · OR | DESIGN | **DECIDED — Temporal only** |
| R3-1 | qualification verifier · provenance verifiers · measurement verifier · new owner (STOP) | ARCHITECTURAL | **DECIDED — application/qualification_result_verifier.py** |
| R3-2 | existing provenance shape · + outcome field · other | ARCHITECTURAL | **DECIDED — reuse existing provenance / binding shape** |
| R3-3 | stay NOT_RUN · artifact-level outcome · other | ARCHITECTURAL | **DECIDED — failure recorded in the verification artifact outcome; MULTIPLICITY_STATUSES unchanged** |

```text
all 14 decisions were recorded by the Human Owner on 2026-10-01 and materialized in
docs/governance/2026-10-01-vs02d-qualification-criteria-decision.md (CHG-2026-09-071).
Implementation remains NOT AUTHORIZED.
```

---

## Verification of this phase

```text
git diff --check ................ clean
source canonical semantics ...... ZERO-DIFF
tests .......................... ZERO-DIFF
contracts ...................... ZERO-DIFF
governance ..................... ZERO-DIFF
CHANGE-LEDGER .................. ZERO-DIFF
H03 LOCK ....................... ZERO-DIFF (read-only input)
Frozen Zone .................... ZERO-DIFF
data acquisition ............... ZERO
orders ......................... ZERO
commit / push .................. NOT DONE / NOT DONE
files created by this phase ..... this sheet only
NOT run: pytest · Binance · qualification · certification · new calibration
```

---

## Final Output

```text
VS-02D B.4 = COMPLETE

Decision Sheet:  docs/system-reconstruction/12-vs02d/VS-02D-PHASE-B4-HUMAN-DECISION-SHEET.md
14 parameters:   ALL OPEN
Governance:      NOT MATERIALIZED
Implementation:  NOT AUTHORIZED
Commit:          NOT DONE
Push:            NOT DONE
```

```text
STOP — the next step is the Human completing this Decision Sheet.
```

---

## R2-1 — Replication Acquisition Scope

**Decision Type:** DESIGN

### Current Status

```text
OPEN
```

### What this decision means

```text
Whether, and with which data, the replication dimensions may be measured at all:
symbol · interval · time window · provider for Temporal Replication and for Cross-Market
Replication, or an explicit NO ACQUISITION.
```

### Calibration Evidence

```text
(B.3 §6; CALIBRATION ONLY)
existing local data: BTCUSDT-1h.csv and ETHUSDT-1h.csv, 52,000 hourly bars each, 52 non-overlapping
1,000-bar windows per symbol — sufficient to calibrate the METHOD, not to replicate H03
no second symbol and no second window exist inside the canonical H03 foundation
the current canonical run holds a single 1,000-bar window for BTCUSDT spot
historical uses of BTCUSDT / ETHUSDT / SOLUSDT elsewhere are research artifacts, NOT approved scope
```

### Candidate A

```text
Temporal Replication on the same symbol: an approved non-overlapping window
```
```text
Evidence:  DESIGN CHOICE (LOW · REAL DATA for the method only)
Trade-off: cheapest genuinely-independent dimension
H03 impact: unavailable today — requires an approved window and a new canonical acquisition
Risk:      window selection can become result-driven; the window must be declared before measuring
```

### Candidate B

```text
Cross-Market Replication on an approved compatible symbol (for example BTC -> ETH)
```
```text
Evidence:  DESIGN CHOICE (LOW · REAL DATA for the method only)
Trade-off: stronger external validity; also a stronger claim about portability
H03 impact: unavailable today — requires an approved symbol and its own data
Risk:      the compatibility rule (R2-6) and provider rule (R2-7) are undecided, so a symbol chosen
           now would prejudge them
```

### Candidate C

```text
NO ACQUISITION
```
```text
Evidence:  DESIGN CHOICE (NONE)
Trade-off: keeps the slice fully read-only
H03 impact: replication stays NOT_RUN (current state)
Risk:      the replication criterion cannot progress
```

### Recommended Decision-Support Position

```text
NOT ADOPTED · NOT GOVERNANCE · NOT IMPLEMENTATION AUTHORIZATION

Decision support only: this is the earliest blocker of D-R2 — until a scope exists, R2-2..R2-5 have
no runtime meaning. No acquisition occurred in this phase and none is authorized.
```

### HUMAN DECISION

```text
[ ] A  Temporal scope: symbol ____ interval ____ window ____ provider ____
[ ] B  Cross-Market scope: symbol ____ interval ____ window ____ provider ____
[ ] A and B
[ ] NO ACQUISITION
[ ] KEEP OPEN
```

### Human Rationale

```text
...
```

---

## R2-2 — Replication Comparison Metrics

**Decision Type:** EMPIRICAL

### Current Status

```text
OPEN
```

### What this decision means

```text
Which quantity is compared between the primary evidence and the replication evidence, and whether
"same statistic" and "same distribution characteristic" are required.
```

### Calibration Evidence

```text
(B.3 §6.4; CALIBRATION ONLY)
measurable from existing local data: the directional edge statistic (net bps after 17 bps cost) ·
sign agreement · dispersion · CI width / overlap · relative deviation
CI overlap at this sample size is nearly vacuous (temporal 0.98 · cross-market 1.00)
any new distribution-shape metric would require new canonical semantics -> STOP, none was created
```

### Candidate A

```text
same directional edge statistic only
```
```text
Evidence:  EMPIRICALLY SUPPORTED (HIGH · REAL DATA)
Trade-off: simplest and most comparable; says nothing about path or dispersion
H03 impact: n/a today (no replication data)
Risk:      a single scalar can match by coincidence
```

### Candidate B

```text
edge statistic + sign agreement
```
```text
Evidence:  EMPIRICALLY SUPPORTED (MEDIUM · REAL DATA) — same-sign rates measured at 0.78 temporal /
           0.80 cross-market
Trade-off: adds a directional statement that is cheap and interpretable
H03 impact: n/a today
Risk:      sign is scale-free, so it can pass while magnitudes diverge
```

### Candidate C

```text
edge statistic + dispersion + interval comparison
```
```text
Evidence:  EMPIRICALLY SUPPORTED (LOW) — interval overlap accepted 0.98-1.00 of pairs, so it
           discriminates little at these sample sizes
Trade-off: richer description, weaker discrimination
H03 impact: n/a today
Risk:      creates an impression of rigour while accepting nearly everything
```

### Recommended Decision-Support Position

```text
NOT ADOPTED · NOT GOVERNANCE · NOT IMPLEMENTATION AUTHORIZATION

Decision support only: the edge statistic plus sign agreement are the only combination measured
here that is both discriminating and interpretable; the interval-based candidate is effectively
non-discriminating at this scale.
```

### HUMAN DECISION

```text
[ ] A   [ ] B   [ ] C   [ ] another set (state it)   [ ] KEEP OPEN

same statistic required?                 YES / NO
same distribution characteristic required? YES / NO
```

### Human Rationale

```text
...
```

---

## R2-3 — Replication Acceptance Condition

**Decision Type:** EMPIRICAL

### Current Status

```text
OPEN
```

### What this decision means

```text
What makes the replication evidence acceptable: a sign rule, an absolute delta threshold, a
relative deviation, an interval-overlap rule, or another stated condition.
```

### Calibration Evidence

```text
(B.3 §6.3; CALIBRATION ONLY — descriptive, pairs are overlapping so no significance is claimed)
temporal replication (window k vs k+2, 100 pairs)
  median |delta| 30.0 bps · p90 97.7 bps
  same sign 0.78 · |delta|<=5 0.08 · <=10 0.21 · <=20 0.40 · <=50 0.66 · <=100 0.90
  relative <=25% 0.23 · <=50% 0.39 · <=100% 0.60 · CI overlap 0.98
cross-market replication (BTC vs ETH, 104 pairs)
  median |delta| 44.4 bps · p90 102.1 bps
  same sign 0.80 · |delta|<=5 0.02 · <=10 0.09 · <=20 0.25 · <=50 0.54 · <=100 0.88
  relative <=25% 0.09 · <=50% 0.28 · <=100% 0.54 · CI overlap 1.00
the h-xsec determinism tolerance 1e-6 would accept 0 pairs and is NOT a research replication rule
```

### Candidate A

```text
same sign
```
```text
Evidence:  EMPIRICALLY SUPPORTED (MEDIUM · REAL DATA) — 0.78 / 0.80 acceptance
Trade-off: interpretable "direction preserved"; ignores magnitude
H03 impact: n/a today
Risk:      accepts a tiny replicated edge as readily as a large one
```

### Candidate B

```text
absolute delta <= X bps
```
```text
Evidence:  EMPIRICALLY SUPPORTED (MEDIUM · REAL DATA) — acceptance 0.08/0.21 (X=5/10) temporal and
           0.02/0.09 cross-market; X=50 gives 0.66/0.54
Trade-off: directly controls magnitude agreement; highly sensitive to X
H03 impact: n/a today
Risk:      cross-market deltas are systematically larger, so a single X makes the two dimensions
           unequal in difficulty
```

### Candidate C

```text
interval overlap
```
```text
Evidence:  EMPIRICALLY SUPPORTED (LOW) — accepts 0.98 temporal / 1.00 cross-market
Trade-off: weakest discrimination of all measured candidates
H03 impact: n/a today
Risk:      near-vacuous at n ≈ 20 per window; would accept almost any pair
```

### Recommended Decision-Support Position

```text
NOT ADOPTED · NOT GOVERNANCE · NOT IMPLEMENTATION AUTHORIZATION

Decision support only: the measured range spans from near-vacuous (interval overlap) to very strict
(delta <= 10 bps). Same-sign acceptance is the middle ground; the Human owns where to sit.
```

### HUMAN DECISION

```text
[ ] A  same sign
[ ] B  absolute delta <= X bps      X = ______
[ ] C  interval overlap
[ ] D  relative deviation <= X%     X = ______
[ ] another condition (state it)
[ ] KEEP OPEN
```

### Human Rationale

```text
...
```

---

## R2-4 — Replication Minimum Sample

**Decision Type:** EMPIRICAL

### Current Status

```text
OPEN
```

### What this decision means

```text
The per-window observation floor for each replication dimension, stated separately for Temporal
and for Cross-Market. Equality between the two may only be asserted if the Human says so.
```

### Calibration Evidence

```text
(B.3 §6.2; CALIBRATION ONLY)
52 non-overlapping 1,000-bar windows per symbol (BTC, ETH); per-window event counts 16-31
windows meeting a long-side floor:
  n >= 5  -> 52/52 (BTC)  52/52 (ETH)
  n >= 10 -> 38/52 (BTC)  41/52 (ETH)
  n >= 15 ->  4/52 (BTC)   3/52 (ETH)
  n >= 20 ->  0/52 (BTC)   0/52 (ETH)
  n >= 30 / 50 -> 0/52 both
```

### Candidate A

```text
5
```
```text
Evidence:  EMPIRICALLY SUPPORTED (LOW) — every window usable
Trade-off: maximal availability
H03 impact: n/a today
Risk:      admits windows too small for a stable edge estimate
```

### Candidate B

```text
10
```
```text
Evidence:  EMPIRICALLY SUPPORTED (MEDIUM) — 38-41 of 52 windows usable
Trade-off: balances availability and stability; matches the scale of the canonical run (n = 14)
H03 impact: n/a today
Risk:      still small in absolute terms
```

### Candidate C

```text
15 or 20
```
```text
Evidence:  EMPIRICALLY SUPPORTED (MEDIUM) — 4/3 windows at 15; ZERO at 20
Trade-off: strong stability requirement
H03 impact: n/a today
Risk:      a floor of 20 makes replication impossible at this window scale, i.e. the criterion
           becomes permanently NOT_RUN rather than informative
```

### Recommended Decision-Support Position

```text
NOT ADOPTED · NOT GOVERNANCE · NOT IMPLEMENTATION AUTHORIZATION

Decision support only: the measured availability curve is steep between 10 and 20; the choice is a
stability-versus-attainability trade-off. Temporal and Cross-Market must each be stated.
```

### HUMAN DECISION

```text
Temporal      [ ] 5  [ ] 10  [ ] 15  [ ] 20  [ ] other ______  [ ] KEEP OPEN
Cross-Market  [ ] 5  [ ] 10  [ ] 15  [ ] 20  [ ] other ______  [ ] KEEP OPEN
[ ] same rule for both  (only valid if the Human states it explicitly)
```

### Human Rationale

```text
...
```

---

## R2-5 — Replication Under-populated Handling

**Decision Type:** DESIGN (with EMPIRICAL structure)

### Current Status

```text
OPEN
```

### What this decision means

```text
What the replication criterion reports when a replication window or dimension is below its R2-4
floor, stated separately for Temporal and Cross-Market.
```

### Calibration Evidence

```text
(B.3 §6.2, §6.5; CALIBRATION ONLY)
a floor of 20 leaves 0 of 52 windows eligible on either symbol — the handling rule would then
decide the entire criterion on the calibrated data, exactly as R1-3 does on H03
```

### Candidate A

```text
NOT_RUN
```
```text
Evidence:  ARCHITECTURALLY SUPPORTED (MEDIUM · EXISTING CODE)
Trade-off: honest; keeps the criterion unresolved
H03 impact: replication NOT_RUN (its current state)
Risk:      none statistical
```

### Candidate B

```text
FAIL
```
```text
Evidence:  DESIGN CHOICE (LOW)
Trade-off: definite verdict
H03 impact: n/a today
Risk:      converts "insufficient data" into "replication disproved"
```

### Candidate C

```text
EXCLUSION_WITH_RECORD
```
```text
Evidence:  DESIGN CHOICE (LOW)
Trade-off: preserves evaluability where enough evidence remains
H03 impact: n/a today (no replication data at all)
Risk:      SELECTION-BIAS RISK — excluding under-populated windows can systematically drop the
           harder dimension (cross-market deltas exceed temporal ones), which flatters the result;
           exclusion must never be silent
```

### Recommended Decision-Support Position

```text
NOT ADOPTED · NOT GOVERNANCE · NOT IMPLEMENTATION AUTHORIZATION

Decision support only: NOT_RUN is the only candidate that needs no new semantics; exclusion requires
an explicit record and an explicit empty-set rule, both of which the Human must own.
```

### HUMAN DECISION

```text
Temporal      [ ] NOT_RUN  [ ] FAIL  [ ] EXCLUSION_WITH_RECORD  [ ] other ______  [ ] KEEP OPEN
Cross-Market  [ ] NOT_RUN  [ ] FAIL  [ ] EXCLUSION_WITH_RECORD  [ ] other ______  [ ] KEEP OPEN
```

### Human Rationale

```text
...
```

---

## R1-2 — Robustness Minimum Sample

**Decision Type:** EMPIRICAL

### Current Status

```text
OPEN
```

### What this decision means

```text
The per-partition observation floor below which a partition cannot carry a verdict.
`_edge_stats` requires this argument positionally, so no producer can be written without it.
```

### Calibration Evidence

```text
(B.3 §5.2; CALIBRATION ONLY)
H03 single partition n = 14 per direction
  floor 5  -> 1 eligible / 0 under-populated -> criterion evaluable
  floor 10 -> 1 eligible / 0 under-populated -> criterion evaluable
  floor 15 -> 0 eligible / 1 under-populated -> decided by R1-3
  floor 20 / 25 / 30 / 40 / 50 -> same as 15
existing code default is n = 10, recorded by governance as a documentation gap
(docs/governance/2026-09-16-certification-authority-consolidation.md §12 item 16) — NOT adopted
Certification's n >= 50 is a different plane and is not inherited
```

### Candidate A

```text
floor = 5
```
```text
Evidence:  EMPIRICALLY SUPPORTED (LOW) — qualifies every partition here but tests little
Trade-off: maximal evaluability, minimal filtering of noise
H03 impact: evaluable (1 eligible partition)
Risk:      admits unstable small partitions; the null behaviour at floor 5 is the weakest measured
```

### Candidate B

```text
floor = 10
```
```text
Evidence:  EMPIRICALLY SUPPORTED (MEDIUM via H03) + EXISTING CODE (as a default, not as governance)
Trade-off: keeps the current H03 partition eligible while excluding very small slices
H03 impact: evaluable (1 eligible partition)
Risk:      adopting the existing code default by inertia would convert an undocumented default
           into governance semantics — it must be an explicit Human choice
```

### Candidate C

```text
floor = 15 or higher
```
```text
Evidence:  EMPIRICALLY SUPPORTED (MEDIUM) — makes H03 under-populated
Trade-off: strong protection against under-powered partitions; at this run's scale it removes
           all usable partitions
H03 impact: 0 eligible / 1 under-populated -> the outcome is R1-3's alone
Risk:      a criterion that can never be evaluated on the current run
```

### Recommended Decision-Support Position

```text
NOT ADOPTED · NOT GOVERNANCE · NOT IMPLEMENTATION AUTHORIZATION

Decision support only: floors 5 and 10 both leave H03 evaluable; the difference between them is a
strictness preference, and floor >= 15 converts R1 into an under-populated-handling question.
```

### HUMAN DECISION

```text
[ ] 5
[ ] 10
[ ] 15+
[ ] another value (state it)
[ ] KEEP OPEN
```

### Human Rationale

```text
...
```

---

## R1-3 — Under-populated Partition Handling

**Decision Type:** DESIGN (with EMPIRICAL structure)

### Current Status

```text
OPEN
```

### What this decision means

```text
What the criterion reports when a declared partition holds fewer observations than R1-2's floor —
i.e. which criterion status (PASS is never an option here) results, and how the shortfall is
recorded.
```

### Calibration Evidence

```text
(B.3 §5.5; CALIBRATION ONLY)
on the current H03 run, floor >= 15 leaves ZERO usable partitions
  NOT_RUN               -> criterion unresolved; qualification cannot reach QUALIFIED
  FAIL                  -> states a negative result that was never measured
  EXCLUSION_WITH_RECORD -> with one partition, the remaining set is EMPTY
any exclusion design that needs a declared exclusion-policy object would require new governance
semantics and is a STOP condition rather than an implementation detail
```

### Candidate A

```text
NOT_RUN
```
```text
Evidence:  ARCHITECTURALLY SUPPORTED (MEDIUM · EXISTING CODE) — the criterion vocabulary already
           has NOT_RUN and the qualification producer already yields NOT_RUN for a missing criterion
Trade-off: honest "not tested" statement; leaves the claim unresolved
H03 impact: criterion NOT_RUN -> Qualification NOT_QUALIFIED
Risk:      none statistical; the cost is that the run stays unresolved
```

### Candidate B

```text
FAIL
```
```text
Evidence:  DESIGN CHOICE (LOW) — no existing behaviour treats an unmeasured criterion as FAIL
Trade-off: produces a definite verdict
H03 impact: criterion FAIL -> Qualification NOT_QUALIFIED
Risk:      asserts robustness failure from an absence of evidence (an over-claim in the negative
           direction), which conflicts with the project's fail-closed, evidence-first stance
```

### Candidate C

```text
EXCLUSION_WITH_RECORD
```
```text
Evidence:  DESIGN CHOICE (LOW)
Trade-off: keeps the criterion evaluable where a population exists
H03 impact: with one partition the remaining evidence set is EMPTY — the rule must then state what
           an empty set means (a vacuously PASSing rule would be a fabrication)
Risk:      SELECTION-BIAS RISK — dropping the partitions that are hard to populate can accept a
           rule that only ever sees easy slices; silent exclusion is forbidden
```

### Recommended Decision-Support Position

```text
NOT ADOPTED · NOT GOVERNANCE · NOT IMPLEMENTATION AUTHORIZATION

Decision support only: NOT_RUN is the only candidate already expressible in the existing contract
without asserting an unmeasured result; FAIL and EXCLUSION_WITH_RECORD both introduce new meaning
that the Human must own explicitly.
```

### HUMAN DECISION

```text
[ ] A  NOT_RUN
[ ] B  FAIL
[ ] C  EXCLUSION_WITH_RECORD (state the record requirement and the empty-set rule)
[ ] KEEP OPEN
```

### Human Rationale

```text
...
```
