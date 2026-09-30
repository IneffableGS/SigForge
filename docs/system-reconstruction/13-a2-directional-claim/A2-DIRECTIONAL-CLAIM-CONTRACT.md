# A2 — Directional Return Claim Contract (MATERIALIZED)

> **Status:** `APPROVED` (2026-09-30, approved by Human).
> **Approval scope is exactly this document.** It is not an approval of `R1`,
> `R2`, Certification, D7, execution, production authority, `REAL_TRADING_ELIGIBLE`
> or any threshold. `R1`/`R2` remain `DEFERRED`.
> **Baseline:** `master` @ `06692c9`, 2026-09-30. Frozen Zone ZERO-DIFF.
> **Provenance:** A1 = B materialized (`HG-A1-DIRECTIONAL-CLAIM-2026-09-30`,
> Change Ledger `CHG-2026-09-070`) · A2 boundary approval
> (`A2-DIRECTIONAL-CLAIM-APPROVAL.md`) · pin resolution
> (`A2-P1-P7-PIN-RESOLUTION-AUDIT.md`) · Human decision sheet
> (`A2-FINAL-HUMAN-DECISION-SHEET.md`).
> **Scope of this materialization:** only already-decided semantics are recorded.
> No identity, Human Gate, threshold, binding namespace or execution-spine change
> is introduced.

---

## 1. Recorded Human Decisions

```text
P4 = P4-A        no bps noise band; falsification = ci_upper < 0
P5 = P5-A        accept the existing one_sided_p_value (i.i.d. normal approximation)
Q7 = Q7-B        no separate directional minimum-n threshold
M1 = M1-A        LONG + SHORT belong to the same multiplicity family

R1 = DEFERRED    robustness criterion not defined
R2 = DEFERRED    replication criterion not defined
```

Prior decisions carried into this contract, unchanged (not reopened):

| Item | Value | Provenance |
|---|---|---|
| Q1 criterion | `edge_bps > 0 AND ci_low_bps > 0` (threshold 0) | Human A2 decision set (2026-09-30) |
| Q2 sample unit | `sample_n` = raw valid observations | Human A2 decision set |
| Q3 evaluation boundary | declared cutoff + evaluation window + boundary purge ≥ horizon, carried by the per-run evaluation contract | Human A2 decision set |
| Q4 / P1 / P2 / P3 / Q8 | block bootstrap over raw observations; block = `max(1, int(sqrt(n)))`; `R = 5000`; per-window derived seed; single-sided percentile `lower = q(1 − ci_level)`, `upper = q(ci_level)`; `ci_level = 0.95` | Human A2 decision set + canonical-owner audit |
| Q5 / P7 | one direction = one claim; explicit `direction = ±1` | Human A2 decision set + audit |
| Q6 / P6 | discriminator via the existing `evaluation_contract_ref`; `claim_type = DIRECTIONAL_RETURN`; no new field | Human A2 decision set + audit |

---

## 2. Materialized Contract (normative)

### 2.1 Claim identity and type

```text
claim_type = DIRECTIONAL_RETURN        (additive value; IC semantics unchanged)
direction  = +1 (LONG) | -1 (SHORT)    (explicit; one direction per claim)

carrier: the EXISTING ClaimSubmission / ClaimVerdict path
discriminator: the existing identity-bearing QualificationResult.evaluation_contract_ref
               (claim_plane = IC | DIRECTIONAL_RETURN)
```

```text
NOT created: DirectionalClaimId · DirectionalAttemptId · DirectionIdentity ·
             any new identity namespace · any new Human Gate
NOT modified: ResearchAttempt identity · DeclaredSearchSpace identity ·
              ReplayManifest authority · DatasetIdentity ·
              QualificationResult identity (no new payload field)
```

Direction is a **Claim-level semantic dimension**, not an identity dimension.
The claim resolves it explicitly (option A of P7); the evidence trace id is a
one-way hash and is never reverse-read.

### 2.2 Evidence, statistic, sample unit, cost

| Item | Materialized value |
|---|---|
| Evidence | `RESEARCH_OOS_EDGE` via `AlphaEvidence` + `EvidenceIdentityV1` (Research Evidence; not IC, not `DIRECTIONAL_TRADE_EDGE`, not ExecutionTruth/EconomicSample) |
| Statistic | `edge_bps = mean(direction-signed forward returns in bps) − cost_bps` |
| `sample_n` | raw valid directional forward-return observations. **Not** an independent-sample count; no `effective_n` |
| Cost basis | research modeled cost only (`17 bps` = `CONSERVATIVE_MODEL`). Never realized cost; `EconomicSample` not involved |
| Horizon | the run/hypothesis-declared horizon (no claim-level default) |

### 2.3 Evaluation boundary (Q3)

```text
declared evaluation cutoff
+ declared evaluation window
+ boundary purge >= horizon
```

Carried by the existing per-run `evaluation_contract.json` (extended), whose
sha256 is already `QualificationResult.evaluation_contract_ref`.

```text
the boundary defines the Claim population and prevents boundary contamination;
it is NOT required to remove overlap INSIDE the population (that is 2.4)
NOT modified: ReplayManifest identity · DatasetIdentity identity ·
              DatasetIdentity.dataset_window (stays metadata-only)
```

### 2.4 Dependence and confidence interval (Q4, P1, P2, P3, Q8)

```text
population          = raw overlapping observations (NOT resampled down to
                      non-overlapping samples)
method              = circular block bootstrap
primitive           = claim_stats.circular_block_bootstrap_means
block length        = max(1, int(sqrt(n)))
repetitions R       = ClaimPolicy.bootstrap_r = 5000
base seed           = the claim submission's seed
per-window seed     = derive_window_seed(base_seed, window_index)
ci_level            = ClaimPolicy.ci_level = 0.95
percentile (single-sided):
                      lower = q(1 - ci_level) = q(0.05)
                      upper = q(ci_level)     = q(0.95)
```

```text
This is existing canonical Claim Plane semantics. Changing it requires a new
Human decision.
NOT q(0.025)/q(0.975). No BCa · no studentized bootstrap · no Newey-West ·
no HAC · no effective-N.
```

### 2.5 Criterion (Q1)

```text
edge_bps > 0   AND   ci_low_bps > 0          (threshold = 0)
```

No 22 bps, no 50, no 200×3 is introduced as a directional threshold.

### 2.6 Falsification (P4-A)

```text
Directional falsification = ci_upper < 0
NO bps noise band is defined.
```

```text
17 bps = research CONSERVATIVE_MODEL   (never a falsification band)
22 bps = Certification threshold       (never a falsification band)
```

The IC-unit `falsifiable_ic_range` is not carried over; only the unit-agnostic
half of `decide_falsified` is reused.

### 2.7 Multiplicity (P5-A, M1-A)

```text
correction procedure = Holm step-down (RG-06, closed)
p-value input        = existing multiplicity_governance.one_sided_p_value(mean, std, n)
distributional assumption = i.i.d. normal approximation   (explicitly accepted)
family               = the declared research-attempt / hypothesis family
family membership    = LONG and SHORT of one hypothesis share ONE family
                       -> when both directions are tested, m >= 2
```

```text
Holm correction (closed)  !=  p-value construction (not previously closed)
This Human decision explicitly accepts the existing p-value construction for
Directional Claim multiplicity ordering.

NOT introduced: bootstrap p-value · dependence-consistent p-value ·
                studentized bootstrap · BCa · Newey-West · HAC
NOT changed: bootstrap R · bootstrap seed · CI construction
NOT changed: ResearchAttempt identity · DeclaredSearchSpace identity
```

Counting rule (contract-level, no new identity): the family's test count is
**claim-level** — one test per (attempt × direction) claim under the family. The
two direction claims are never minted as two attempt identities; duplicate
attempt identities remain fail-closed.

### 2.8 Minimum sample (Q7-B)

```text
no separate directional minimum-n threshold is added.
```

Claim validity continues to be determined by the full existing Claim Plane
contract (evidence validity, statistic, CI, criterion, multiplicity,
falsification) — **not** by any minimum count.

```text
Directional Claim != Certification n >= 50
Directional Claim != IC Claim   n >= 200 x 3
Directional Claim != code default n = 10

n = 10 remains a CODE DEFAULT with a recorded governance documentation gap.
It is NOT promoted to governance semantics by this contract.
NOT created: directional_min_samples (or any equivalent field)
```

### 2.9 Robustness and replication (R1, R2)

```text
R1 = DEFERRED
R2 = DEFERRED
```

```text
regime-sliced-edge-v1    = run-defined, LONG-only, same dataset, 22 bps internal,
                           existence + sha256 verification only
                           -> NOT a canonical directional robustness criterion
cycle-agreement-v1       = same dataset split into thirds
                           -> NOT independent replication
h_xsec_4h_replication.py = research-only, AUTHORITY=NONE
                           -> NOT canonicalized on this basis
```

No placeholder criterion is created. The criteria remain unmet, so
`build_qualification_result` yields `NOT_RUN` for `robustness` and `replication`
and `QUALIFIED` is **unreachable by design** until a Human defines them.

---

## 3. Claim → Qualification Boundary

```text
ClaimVerdict (status + content fingerprint)
        ↓
QualificationResult  (claim_status, claim_verdict_fingerprint,
                      evaluation_contract_ref carrying claim_plane,
                      criterion_results[oos|robustness|replication|multiplicity],
                      research_unit_lock_sha256)
        ↓
existing producer/verifier/store — UNCHANGED
```

Historically: the existing IC Claim path is additive-compatible. No existing
`ClaimVerdict`, `QualificationResult` or Certification object is rewritten, and
no historical fingerprint changes (the claim type is carried by the per-run
evaluation contract ref; historical refs are untouched).

---

## 4. Contract Validation (read-only)

| Check | Result |
|---|---|
| `identity` | no new namespace; `ResearchAttempt` / `DeclaredSearchSpace` / `QualificationResult` identities untouched → **PASS** |
| `claim_type` | additive `DIRECTIONAL_RETURN` value on the existing `ClaimSubmission` → **PASS** |
| `direction` | explicit `±1`, claim-level → **PASS** |
| `block` | `max(1, int(sqrt(n)))` — canonical reuse → **PASS** |
| `bootstrap_r` | `5000` — canonical reuse → **PASS** |
| `seed` | submission seed + `derive_window_seed` — canonical reuse → **PASS** |
| `CI` | single-sided `q(0.05)` / `q(0.95)` at 95% — canonical reuse → **PASS** |
| `falsification` | `ci_upper < 0`, no band → reuse of existing unit-agnostic semantics → **PASS** |
| `p-value` | existing `one_sided_p_value`, assumption accepted → **PASS** |
| `multiplicity family` | declared attempt/hypothesis family carries LONG+SHORT without new identity → **PASS** (verified: `research_attempt.py` and `attempt_enumeration.py` contain no direction axis; `evaluate_multiplicity` takes integer counts) |
| `minimum n` | no threshold added; `n=10` stays a code default; `50` stays Certification; `200×3` stays IC → **PASS** |
| `R1` / `R2` | recorded as DEFERRED, not as resolved → **PASS** |

```text
no new identity          PASS
no new Human Gate        PASS
no threshold mutation    PASS
no Certification change  PASS
no D7 change             PASS
no execution-spine change PASS
no historical rewrite    PASS
```

---

## 5. Authorized by this Approval

```text
Claim producer implementation      AUTHORIZED (application layer only)
Directional claim execution        AUTHORIZED (one real historical run)
Qualification wiring               AUTHORIZED (call the existing producer)
new focused tests                  AUTHORIZED
new migrations                     NOT AUTHORIZED
EvaluationLedger semantic change   NOT AUTHORIZED
Frozen Zone change                 NOT AUTHORIZED
```

```text
STILL NOT AUTHORIZED
  R1 robustness criterion        (DEFERRED)
  R2 replication criterion       (DEFERRED)
  Certification / D7 / C06-C08 / OMS / execution spine
  REAL_TRADING_ELIGIBLE or any threshold change
  any new identity namespace, Human Gate or binding namespace
```

---

## 6. Approval Block (Human)

```text
A2 Contract            = MATERIALIZED
A2 Contract Approval   = APPROVED
Implementation Ready   = YES

Approved by: Human          Date (UTC): 2026-09-30
Approval scope: this document only; R1/R2 remain DEFERRED
```

`Implementation Ready = YES` means *authorized*, not *implemented*. Implementation
must still respect the file-set boundary of the authorizing task: if the
required change falls outside `src/sigforge/application/` (plus tests and the A2
docs directory), the task must stop and report a capability gap rather than
widening scope.
