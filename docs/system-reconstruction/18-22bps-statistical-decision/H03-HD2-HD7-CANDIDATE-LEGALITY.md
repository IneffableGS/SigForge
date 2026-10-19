# H03 — HD-2 … HD-7 Candidate Legality Review

> **Type:** read-only legality review (`AUDIT ONLY — NON-CANONICAL`).
> No measurement, no CI, no comparison, no contract lock, no code, no commit,
> no push, no order.
> **Baseline:** `master` @ `26130fa`, branch `master`, 2026-09-30.
> **Purpose:** convert "I do not know how to choose HD-2 … HD-7" into a
> **verified legal candidate space**. Classifications are legality verdicts, not
> preferences: no BEST / WORST / RECOMMENDED / WINNER / SCORE / RANKING appears
> in this document.

## Claim labels (mandatory, per Anti-Drift Protocol §1)

```text
FACT        verified in the repository, with file / artifact evidence
INFERENCE   derived reasoning from facts; never presented as fact
UNKNOWN     cannot be determined from the repository
BLOCKER     prevents progress without a Human decision
PROPOSAL    a design not yet approved
```

---

## 1. Executive Result

```text
Audit only
No decision selected
No measurement performed
```

```text
HD-2  F1 HAC               ELIGIBLE_WITH_CONDITION
HD-2  F2 Moving Block      ELIGIBLE_WITH_CONDITION
HD-2  F3 Stationary        ELIGIBLE_WITH_CONDITION
HD-2  F4 Overlap analytic  BLOCKED             (no mathematical definition exists)

HD-3  parameter sets for F1 / F2 / F3   ELIGIBLE_WITH_CONDITION
HD-3  parameter set for F4              NOT_APPLICABLE
HD-3  "try values then keep the best"   BLOCKED (post-hoc selection)

HD-4  P1 / P2 / P3 / P4 / P5            ELIGIBLE_WITH_CONDITION

HD-5  none / t-quantile / other         ELIGIBLE_WITH_CONDITION
HD-5  "decide after seeing the CI"      BLOCKED (post-hoc selection)

HD-6  A extend existing contract        BLOCKED
HD-6  B standalone artifact             ELIGIBLE_WITH_CONDITION
HD-6  C reuse existing artifact         BLOCKED

HD-7  confirm existing C1 tail          ELIGIBLE
HD-7  name the CI construction          ELIGIBLE_WITH_CONDITION
HD-7  change the tail convention        BLOCKED
```

```text
One BLOCKER discovered that is larger than any single HD candidate:
the only existing per-run statistical-parameter carrier is a SHARED MUTABLE file.
Two VERIFIED results of the same run reference two different identities for it,
and one of those identities no longer resolves to any file (section 8.3).
```

---

## 2. Baseline

```text
HEAD         26130fac7d67b69a84154decd7254deb5def6807
branch       master
working tree 12 modified tracked files — all pre-existing WIP, unchanged by this
             phase (git diff --name-only == the same 12 paths)
Frozen Zone  git status over
             src/sigforge/layer5_execution · core/config/binance_env.py ·
             core/secrets · application/live_preflight.py ·
             config/small_live · config/soak_demo
             -> EMPTY = ZERO-DIFF
git diff --check            -> exit 0
docs/system-reconstruction/ -> untracked as a whole; no tracked doc change
```

```text
Inherited facts (not re-audited):
    HD-1 = B, LONG / SHORT separately, n = 13 per direction
    horizon = 9 (forward measurement window) · overlap = ALLOW
    economic opportunity = UNDEFINED · cost = 17 bps CONSERVATIVE_MODEL
    hurdle = 22 bps · measurement floor = 10 · certification gate = 50
    EVENT ACF(1) = -0.2552 · N_eff NOT STABLE · 2 overlap pairs, event-order
    lag 1, bar gap 8
The n = 497 / net -3.933 / ci_low -14.895 figures belong to the earlier
STATE-semantics evidence context and are NOT the H03 direction-level event
sample (13 / 13).
```

---

## 3. Global Legality Rules

```text
ELIGIBLE                 a legal mechanism already exists that can carry this
                         candidate end to end, with no missing definition and no
                         governance write.

ELIGIBLE_WITH_CONDITION  the candidate is not illegal, but at least one of the
                         following must exist before adoption: a declared rule,
                         a named formulation, an approved governance artifact
                         (TYPE C/D Human Gate), or a carrier. The condition is
                         named explicitly for every row.

BLOCKED                  adoption would require changing CLOSED semantics,
                         creating new identity / governance machinery, or
                         inventing a mathematical definition that does not exist.
                         BLOCKED is a statement about the CURRENT repository state.

NOT_APPLICABLE           the candidate is meaningless in the current state
                         (e.g. parameters of a family that is itself BLOCKED).
```

```text
Layered test applied to every candidate:
  L1 semantic legality    — does it change a CLOSED semantic
  L2 governance legality  — does it need new governance machinery
  L3 contract legality    — does a contract / formulation / precedent exist
  L4 engineering legality — can it be implemented without crossing a protected
                            boundary or changing an existing identity
  L5 statistical-contract legality — can parameters be pre-locked, and is there
                            post-hoc freedom
```

```text
Governing rules found (FACT, file evidence):
  constitution §C  thresholds (22 / 50 / 200 / 35 / 1d) are owned by
                   layer7_evolution/alpha and pinned by config/governance.yaml +
                   governance/checks/config_invariant.py; "any change requires a
                   Human Gate, an explicit plan, and evidence. Lowering a
                   threshold to make a test or a run pass is forbidden."
  constitution §D  fail-closed: missing / unknown / ambiguous / stale /
                   fingerprint mismatch defaults to BLOCK
  constitution §F  TYPE B read-only audit (no gate) · TYPE C governance artifact
                   (gate required for adoption) · TYPE D research-only
                   implementation (gate required) · TYPE E candidate /
                   certification · TYPE F production boundary · TYPE G Frozen Zone
  constitution §H  amendment requires a Human Gate decision AND a Change Ledger
                   entry AND the motivating evidence
  anti-drift §1    every report claim must be labelled
  anti-drift §3    documentation vs runtime conflict -> mark CONTRACT DRIFT and
                   escalate; never silently choose one side
  anti-drift §4    ambiguity -> REGISTER -> STOP -> REQUEST DECISION
  KNOWN-AMBIGUITIES rule: an ambiguity is never resolved silently by an agent
  FORBIDDEN-SHORTCUTS #6   changing 22 / 50 / 200 / 35 / 3 to fix a failure
  FORBIDDEN-SHORTCUTS #13  a planned capability is not a current capability
  FORBIDDEN-SHORTCUTS #15  code existence is not a verified runtime path
  FORBIDDEN-SHORTCUTS #1/#2 research and the executor may not bypass the
                   research -> certification chain
```

```text
Consequence (INFERENCE): adopting a NEW statistical-parameter policy object, or
implementing an inference family, is TYPE C and/or TYPE D, i.e. it requires an
EXISTING-CLASS Human Gate. That is the normal path the constitution provides; a
candidate that would need genuinely new gate machinery is BLOCKED.
```

---

## 4. HD-2 Legality

### 4.1 F1 — HAC / Newey-West

| Layer | Finding |
|---|---|
| A. Mathematical definition | **FACT** — HAC / Newey-West is a defined, published estimator (kernel-weighted long-run variance). The definition exists outside this repository |
| B. Repository precedent | **FACT** — no implementation, test, contract, artifact or consumer in `src/` or `scripts/` (searched Newey-West / HAC / statsmodels). The prior audit's HAC numbers are audit-only and non-canonical |
| C. H03 compatibility | **INFERENCE** — computable on any ordered 1-D series, but it must *assume* an index. On an irregular event series "lag 1" means "next event" (bar gaps 8–75), so the estimated quantity is defined only relative to that choice |
| D. New assumptions | indexing assumption (event index is the dependence index) · kernel assumption · bandwidth rule · (if used) small-sample treatment |
| E. Parameter dependency | kernel · bandwidth or bandwidth rule · correction treatment |
| F. Post-hoc risk | **FACT** — the C1 lower endpoint moves with the bandwidth, so the parameter is a direct lever on the decision |
| G. Governance impact | TYPE D implementation requires a Human Gate + Change Ledger entry; no new gate machinery |
| H. Engineering impact | new production module + tests; the coverage gate (`config/governance.yaml` coverage) applies; no Frozen Zone path; the architecture-boundary check forbids only `contracts -> layer*`, research-prediction `-> layer5_execution`, `cli -> layer5_execution` |
| I. **Final legality** | **ELIGIBLE_WITH_CONDITION** — conditions: (1) the formulation must be named from an authoritative source, not authored here; (2) kernel + bandwidth rule declared and locked BEFORE measurement; (3) TYPE D Human Gate before implementation |

### 4.2 F2 — Moving Block Bootstrap

| Layer | Finding |
|---|---|
| A. Mathematical definition | **FACT** — MBB is a defined, published resampling scheme |
| B. Repository precedent | **FACT** — a *circular* block core exists (`layer7_evolution/alpha/claim_stats.circular_block_bootstrap_means`), reused by `application/event_qualification_statistics.py`; a non-circular moving-block implementation does not exist. Per FORBIDDEN-SHORTCUTS #15, code existence alone is not a verified path for H03 |
| C. H03 compatibility | **INFERENCE** — the estimator applies, but the block length is in event units and cannot express the 9-bar window; at n=13 the resample support is small (31,824 / 3,003 / 165 / 15 distinct resamples for L = 2 / 3 / 5 / 9) |
| D. New assumptions | block assumption (dependence vanishes beyond `L` events) · tail convention (percentile) · the resample is the uncertainty model |
| E. Parameter dependency | block length or block rule · R · seed · tail |
| F. Post-hoc risk | **FACT** — the interval position and width move with the block length |
| G. Governance impact | TYPE D gate + Change Ledger; each parameter must be a declared contract field |
| H. Engineering impact | new non-circular module, or a parameterisation of the existing core (which hardcodes `floor(sqrt(n))`); tests; coverage gate; no Frozen Zone path |
| I. **Final legality** | **ELIGIBLE_WITH_CONDITION** — conditions: (1) block-length rule declared and justified before measurement; (2) R declared as Monte-Carlo precision; (3) seed discipline chosen (section 6); (4) TYPE D gate |

### 4.3 F3 — Stationary Bootstrap

| Layer | Finding |
|---|---|
| A. Mathematical definition | **FACT** — the stationary bootstrap is defined and published (geometric block lengths with mean `L`) |
| B. Repository precedent | **FACT** — none in `src/` or `scripts/` |
| C. H03 compatibility | **INFERENCE** — same event-unit limitation as F2; at mean `L ≈ 3–9` the expected number of independent blocks is roughly 3–5 at n = 13 |
| D. New assumptions | all of F2's, plus a distributional assumption (exponential decay of dependence in the event index) |
| E. Parameter dependency | mean block length or rule · R · seed · tail |
| F. Post-hoc risk | **FACT** — the mean block length is the same kind of lever as `L` |
| G. Governance impact | TYPE D gate + Change Ledger |
| H. Engineering impact | new module + tests + coverage gate; no Frozen Zone path |
| I. **Final legality** | **ELIGIBLE_WITH_CONDITION** — conditions: (1) mean-block-length rule declared and justified; (2) the geometric decay assumption stated explicitly as an assumption; (3) seed discipline; (4) TYPE D gate |

### 4.4 F4 — Overlap-specific analytic variance

| Layer | Finding |
|---|---|
| A. Mathematical definition | **FACT — DOES NOT EXIST.** No formulation, estimator, test, contract or artifact for an overlap-specific variance appears anywhere in the repository |
| B. Repository precedent | **FACT** — none |
| C. H03 compatibility | **UNKNOWN** — cannot be assessed without a formulation |
| D. New assumptions | not enumerable until a formulation exists |
| E. Parameter dependency | UNAVAILABLE |
| F. Post-hoc risk | cannot be assessed |
| G. Governance impact | adopting it would require authoring a statistical definition, which is itself a STOP condition in this phase |
| H. Engineering impact | blocked by the missing definition, not by engineering |
| I. **Final legality** | **BLOCKED** |

```text
Why BLOCKED and not ELIGIBLE_WITH_CONDITION (FACT + rule):
  the L3 rule of this review states that a candidate with no mathematical
  definition is BLOCKED, and the STOP list forbids supplying F4's definition.
  The family is not NOT_APPLICABLE: it is scientifically live but inadmissible in
  the current repository state until a formulation exists from an authority that
  is entitled to define it.
```

### 4.5 Consolidated HD-2 matrix

| Decision | Candidate | Status | Existing basis | Missing prerequisite | Governance impact | Engineering impact | Statistical impact | Why |
|---|---|---|---|---|---|---|---|---|
| HD-2 | F1 HAC / NY | ELIGIBLE_WITH_CONDITION | published estimator; no repo implementation | kernel + bandwidth rule; declared formula source; TYPE D gate | TYPE D Human Gate + Change Ledger | new module + tests + coverage | adds indexing + kernel + bandwidth assumptions; only the standard-error source changes | definition exists; only the parameterisation and implementation are missing |
| HD-2 | F2 Moving Block | ELIGIBLE_WITH_CONDITION | circular core exists, non-circular does not | block rule; R; seed; TYPE D gate | TYPE D gate + declared parameter fields | new or parameterised module + tests | block length is the assumed dependence span; event units cannot express 9 bars | definition exists; the reusable code is a different variant with a hardcoded rule |
| HD-2 | F3 Stationary | ELIGIBLE_WITH_CONDITION | published estimator; no repo implementation | mean-block rule; R; seed; TYPE D gate | TYPE D gate + declared parameter fields | new module + tests | adds a distributional decay assumption beyond F2 | definition exists; every parameter has no precedent |
| HD-2 | F4 Overlap analytic | BLOCKED | none | the mathematical definition itself | would require authoring a statistical definition | blocked before engineering | the overlap model cannot be specified from the repository | no formulation, no estimator, no precedent; authoring it is a STOP condition |

---

## 5. HD-3 Legality

```text
No parameter VALUE is chosen, searched or evaluated here (measurement-leakage ban).
```

| Family | Parameter | Must exist? | Repository precedent? | Same plane / estimand / unit? | If absent, what is needed | Can the data decide it? | Final legality |
|---|---|---|---|---|---|---|---|
| F1 | kernel | yes (defines the LRV) | none | n/a | Human Decision + named formula | no | ELIGIBLE_WITH_CONDITION |
| F1 | bandwidth / rule | yes | audit-only automatic rule (non-canonical) | no | pre-specified rule; a rule that depends only on n is data-independent of the result | only if deterministic and target-independent | ELIGIBLE_WITH_CONDITION |
| F1 | small-sample treatment | decision required | none (section 7) | n/a | Human Decision | no | ELIGIBLE_WITH_CONDITION |
| F2 | block length `L` / rule | yes | none for this estimand | no | Human Decision; declared pre-measurement | only if declared pre-specified and independent of the target | ELIGIBLE_WITH_CONDITION |
| F2 | `R` | yes | 2,000 (`wave2b` default; event policy `bootstrap_r_min`), 5,000 (`ClaimPolicy.bootstrap_r`) | different planes / estimands | declaration; R is Monte-Carlo precision, not identification | yes, once declared | ELIGIBLE_WITH_CONDITION |
| F2 | seed | yes (bootstrap family) | P1–P5 (section 6) | P3 matches shape | declared seed discipline | no | ELIGIBLE_WITH_CONDITION |
| F2 | tail convention | yes | percentile 2.5% / 97.5% exists | same convention | declaration naming the construction | no | ELIGIBLE_WITH_CONDITION |
| F3 | mean block length / rule | yes | none | no | Human Decision + declared rule | only if pre-specified | ELIGIBLE_WITH_CONDITION |
| F3 | `R`, seed, tail | yes | as F2 | as F2 | as F2 | as F2 | ELIGIBLE_WITH_CONDITION |
| F4 | all parameters | — | — | — | — | — | **NOT_APPLICABLE** (F4 itself is BLOCKED) |

### 5.1 Post-hoc prohibition (L5)

```text
"measure -> try L = 2 / 5 / 9 -> keep the favourable CI"        = BLOCKED
"choose bandwidth after seeing the lower endpoint"              = BLOCKED
"increase R until the result stabilises into the wanted shape"  = BLOCKED

Reason (FACT + governance): the parameter is a direct lever on the C1 lower
endpoint, and existing governance already treats an undeclared search as a
blocking condition — multiplicity_governance.evaluate_multiplicity classifies
tests_conducted > 1 without a declared method as BLOCKED and leaves the method
itself OPEN. An undeclared parameter search is indistinguishable from that pattern.

R specifically (required distinction):
    statistical identification  = the dependence model (L, kernel, bandwidth)
    Monte-Carlo approximation   = R (and, for a bootstrap, the seed)
Increasing R cannot add information about the estimand; it only reduces
simulation noise. Describing a larger R as "more evidence" is unsupported.
```

---

## 6. HD-4 Legality (seed discipline)

| Precedent | Identity binding | Direction separation | Reproducibility | Deterministic | Existing canonical precedent | Legality |
|---|---|---|---|---|---|---|
| **P1** `derive_event_seed(*parts)` (`application/event_qualification_statistics.py:47`) | YES (hash of explicit identity parts) | no (it is a primitive) | YES | YES | YES (used by the EVQ-2 producer) | **ELIGIBLE_WITH_CONDITION** — condition: the identity parts must be the H03 parts (unit / hypothesis / dataset / evidence / cost / R) |
| **P2** `derive_window_seed(base_seed, window_index)` (`layer7_evolution/alpha/claim_stats.py:32`) | indirect (identity comes from the caller's base seed) | no | YES | YES | YES (IC / claim plane) | **ELIGIBLE_WITH_CONDITION** — condition: the base-seed identity must be declared |
| **P3** event producer per-direction composition (`application/event_qualification_producer.py:157-171`) | YES (`policy_ref`, `research_unit_ref`, `hypothesis_ref`, `dataset_ref`, `evidence_fingerprint`, `cost_bps`, `bootstrap_r`, returns) | YES (`"long"` / `"short"`) | YES | YES | YES (canonical producer) | **ELIGIBLE_WITH_CONDITION** — condition: reusing it binds the seed material to `event-qualification-policy-v1`; if H03's contract family differs, the seed-material composition must be re-declared |
| **P4** literal `seed = 0` (`application/directional_claim.py`; `claim_plane_adapter.py:181`) | NO | NO | YES (constant) | YES | YES but weaker | **ELIGIBLE_WITH_CONDITION** — condition: the seed must be recorded as a contract field; see the provenance issue below |
| **P5** caller-supplied `random_seed` recorded as provenance (`contracts/provenance.py:57`; `layer4_decision/provenance.py`) | NO | NO | only if the caller is deterministic | by construction | YES (recording only) | **ELIGIBLE_WITH_CONDITION** — condition: the seed must be frozen before measurement; a freely chosen seed is post-hoc freedom |

### 6.1 The provenance issue

```text
FACT:  a family that derives its seed from identity (P1 / P3) makes the interval
       a function of the declared identity — same identity, same CI.
FACT:  a family that takes a constant or caller-supplied seed (P4 / P5) does not
       place the seed in the identity — two executions under the same declared
       identity but different seeds produce different CIs.
INFERENCE: for bootstrap families (F2 / F3) that is a reproducibility and
       provenance defect, because the recorded identity does not determine the
       recorded interval. For HAC (F1) it is NOT_APPLICABLE (no RNG).
```

```text
Only the facts are classified here. No precedent is recommended; the choice is a
Human decision.
```

---

## 7. HD-5 Legality (small-sample correction)

### 7.1 Distinguish the objects (required)

```text
variance estimator         ddof, the variance plug-in              (exists, ddof = 1)
critical-value correction  t-quantile instead of 1.96              (no precedent)
bootstrap construction     percentile vs basic vs BCa / studentised (percentile exists)
multiplicity correction    Holm / Bonferroni over several tests    (exists, different purpose)
sample-size gate           measurement floor 10 / certification 50 (exists, different purpose)
These five are not interchangeable and are never merged in this review.
```

### 7.2 Precedent check

```text
FACT  searched `src/` for t-critical · df correction · BCa · studentized ·
      finite-sample correction: no canonical small-sample correction for a mean.
FACT  related-but-different items found: `statistics.stdev` (ddof = 1), the fixed
      multipliers 1.96 and the percentile quantiles, plus
      `layer7_evolution/signal_outcome.py :: _bias_correct`, which is a
      direction-bias correctness check and unrelated to statistical bias.
```

### 7.3 Candidates

| Candidate | Statistical meaning | Precedent | Governance | Post-hoc risk | Legality |
|---|---|---|---|---|---|
| **none** | keeps the existing construction (`mean - 1.96·se`, or raw percentile tails). It continues the current canonical construction, extended to a far smaller n than it has been demonstrated on | yes at n ≈ 500; **UNKNOWN** at n = 13 | Human declaration required so that "no correction" is explicit | must be declared before measurement | **ELIGIBLE_WITH_CONDITION** — condition: declared explicitly, with the asymptotic assumption recorded as an assumption |
| **t-quantile** | replaces the critical value; at df = 12 the multiplier is 2.1788 instead of 1.96 (+11.2%), which moves the lower endpoint DOWN, i.e. stricter | none | Human Decision + declared df convention | must be declared before measurement | **ELIGIBLE_WITH_CONDITION** — condition: declared formula and df convention; TYPE C/D gate |
| **other (BCa / studentised / bootstrap-t)** | adds an acceleration or second-order estimation step; a defined published construction, but absent here | none | Human Decision; the extra estimator must be declared | must be declared before measurement | **ELIGIBLE_WITH_CONDITION** — condition: named formulation + declaration; implementation is TYPE D |
| **decide after seeing the CI** | selects the correction by its effect on the decision | — | — | violates the ordering rule | **BLOCKED** |

```text
The t-quantile figures are facts about the correction itself. No CI was computed
in this phase and no outcome was compared.
```

---

## 8. HD-6 Legality (LOCK carrier)

### 8.1 What a carrier would have to hold (inherited FACT list)

```text
population_scope · inference_family · kernel · bandwidth (or rule) ·
block_length / mean_block_length (or rule) · bootstrap_R · seed discipline ·
small_sample_correction · tail semantics · PIT policy · reproducibility statement
```

### 8.2 Option A — extend the existing `evaluation_contract.json`

| Check | Finding |
|---|---|
| owner | run entry path (`application/canonical_research_entry.py`); a sibling variant is produced by `application/directional_claim.py` |
| producer / validator | a producer exists; **no validator exists** for the file's content |
| consumer | the ref is carried by `ResearchUnit.evaluation_contract_ref`, `ResearchAttempt`, `QualificationResult`, `EvidencePackage` |
| sha256 binding | **FACT — the binding is nominal, not content-bound.** The committed H03 result `data/foundation_runs/vs02b-h03/claim/qualification.json` records `evaluation_contract_ref = 1f53846cb38db3d94d06ddd6db16f8a9dd5982a4003ca9015b774cd25c040a52`, which is **exactly** `sha256("vs02b-run-evaluation-contract")`, a synthetic label produced at `application/claim_plane_adapter.py:254` (`_sha256_text`). The file's own sha256 is `ce18f8113b21b190ad4274181d7d2849e57faf3581eedd602c1ec351367e8764` |
| mutation protection | **none** — editing the file's content does not change the recorded ref, so nothing detects the edit |
| versioning | a `kind` string only (`vs02b-run-evaluation-contract-v1`); no migration rule |
| replay behaviour | the ref replays to a constant string, not to content |
| governance authority | TYPE C if adopted as a statistical contract |
| **Final legality** | **BLOCKED** |

```text
Why BLOCKED — note the direction of the argument:
  the `directional_claim` docstring states the existing contract is "never
  rewritten" because its sha256 "is already referenced by a committed
  QualificationResult". The FACT above shows the reference is a label hash, so an
  in-place edit would NOT break it. That is strictly worse than the docstring
  assumes: a carrier with no mutation protection cannot legally lock statistical
  semantics under the fail-closed principle (constitution §D) and the
  reproducibility requirement, because a parameter could change with no
  fingerprint change anywhere in the record.
  Extending this artifact is therefore BLOCKED — not because it breaks a hash,
  but because it cannot detect that it was changed.
```

### 8.3 Evidence that the per-run contract artifacts are mutable

```text
FACT  data/foundation_runs/vs02b-h03/directional_claim/evaluation_contract.json
      current sha256 = 1fe65b3dba8f9fbce931ce13fc8c940cdebebfdae42b6f48710b7fe30fd1cc87
      contains "frozen_at_utc": "2026-09-30T07:29:36.862576+00:00"

FACT  recorded references:
      closure/qualification/short/qualification_result.json -> 1fe65b3d…  (resolves)
      closure/qualification/long/qualification_result.json  -> 749d85dd…  (does NOT
          resolve: no file anywhere in the run hashes to 749d85dd…)
      closure/qualification_store_refs.json records BOTH, each with "verified": true

INFERENCE  the same path is written once per direction by
      `build_directional_evaluation_contract`, and each write embeds a fresh
      `_utc_now()`, so the later write overwrote the earlier direction's contract
      content; one committed, "verified" result therefore references an identity
      that no longer exists on disk.
```

```text
Per anti-drift §3 this is a CONTRACT DRIFT finding and must be escalated rather
than resolved here. Per the KNOWN-AMBIGUITIES rule
(REGISTER -> STOP -> REQUEST DECISION) it is a candidate register entry;
registering it would be a governance write, which this phase does not perform.
```

### 8.4 Option B — standalone statistical contract artifact

| Check | Finding |
|---|---|
| identity | a `kind` + version + payload fingerprint. Primitives exist: `contracts/canonical_serialization.fingerprint`, `persistence/manifest.reproducible_hash`, `_sha256_file` |
| producer / validator / consumer | all would be new. The existing mutation-protection pattern to follow is `research_evidence_builder` (`DECISION_ARTIFACT_ATTACHMENT_KEY`, `EVIDENCE_FINGERPRINT_CONFLICT`, refuse-to-overwrite) plus `qualification_result_verifier(expected_evaluation_contract=…)` |
| binding to the run | `research_run_id` + `run_fingerprint` are already carried into evidence identity |
| binding to `EvidenceIdentityV1` | the identity already carries `lock_sha256` and the refs above; a standalone artifact's sha256 can ride in an existing ref field |
| new identity namespace? | **FACT — not required if** the artifact's sha256 is carried by an existing ref field. **BLOCKED** if it is promoted to an identity-bearing object with its own namespace (explicitly forbidden by this phase) |
| governance | TYPE C artifact → Human Gate + Change Ledger entry |
| **Final legality** | **ELIGIBLE_WITH_CONDITION** — conditions: (1) it must remain a non-identity artifact whose fingerprint is carried by an existing field; (2) it must include overwrite / conflict protection (the existing `EVIDENCE_FINGERPRINT_CONFLICT` pattern); (3) TYPE C Human Gate + Change Ledger |

### 8.5 Option C — reuse an existing canonical artifact

| Candidate artifact | Can it carry the fields? | Finding | Legality |
|---|---|---|---|
| `evaluation_contract.json` (run level) | structurally yes | label-hash binding only; no mutation protection (8.2) | **BLOCKED** |
| `event-qualification-policy-v1` (`application/event_qualification_policy.py`) | **no** | **FACT** — `validate_event_policy` performs an exact-match check and **rejects unknown keys**, so adding `inference_family` / `kernel` / `bandwidth` requires a new policy version and a new Human Decision ref, i.e. modifying a CLOSED policy artifact | **BLOCKED** |
| `MeasurementQualificationThreshold` | no | **FACT** — its own contract marks it measurement-plane-only; the policy module records that forcing event policy into it "would require modifying its semantics, which is an explicit STOP condition" | **BLOCKED** |
| `ResearchUnit` identity payload (`contracts/research_unit.py`) | only by changing the identity | **FACT** — `identity_payload` is the identity source (`computed_identity_sha256`), and `research_unit_resolver` supports `identity_payload_basis` with `base_fields` / `extension_fields`. Using the extension changes the payload version and therefore the unit identity | **BLOCKED** for the existing H03 unit (identity change); a new unit is a different research object, out of scope |
| `EvidencePackage` / `QualificationResult` | no | **FACT** — they carry `evaluation_contract_ref` and criterion slots as references only | **NOT_APPLICABLE** |
| `RunManifest` (`persistence/manifest.py`) | no | **FACT** — records `git_head`, `git_dirty` and config / schema / model file hashes; a reproducibility carrier, not a parameter carrier | **NOT_APPLICABLE** |
| **Final legality (Option C as a whole)** | | no existing canonical artifact can carry the HD-6 field set without either changing CLOSED semantics or changing an identity | **BLOCKED** |

### 8.6 HD-6 carrier matrix

| Carrier | Existing? | Owner | Can hold all fields? | Consumer | Binding | Post-lock protection | Governance risk |
|---|---|---|---|---|---|---|---|
| `evaluation_contract.json` (extended in place) | yes (`vs02b-run-evaluation-contract-v1`) | run entry path | structurally yes | run builders; ref fields on unit / attempt / qualification / evidence package | label hash, not content hash (FACT) | **none** — an edit is invisible to the recorded ref | BLOCKED |
| standalone statistical contract | no | would be new | yes by design | would be new | run id + run fingerprint; sha256 into an existing ref field | available pattern: fingerprint + refuse-to-overwrite (`EVIDENCE_FINGERPRINT_CONFLICT`), `qualification_result_verifier` expected-ref check | TYPE C gate + Change Ledger; BLOCKED if promoted to an identity object |
| existing canonical artifact (any) | partially | see 8.5 | no | — | — | — | each option is BLOCKED or NOT_APPLICABLE as tabulated |

```text
No carrier is recommended. The facts are: one existing carrier has no mutation
protection; the standalone carrier is legal only in its non-identity form; every
reuse path either mutates CLOSED policy semantics or changes an identity.
```

---

## 9. HD-7 Legality (C1 tail semantics)

### 9.1 A — can C1 be confirmed?

```text
FACT  the threshold is governance-locked: config/governance.yaml holds
      production_min_edge_bps: 22.0 and certification_min_samples: 50, and the
      BLOCK-severity config_invariant check verifies by AST that
      PRODUCTION_MIN_EDGE_BPS in layer7_evolution/alpha/production_contract.py and
      has_sufficient_evidence(min_samples=...) in research_evaluation.py match.
FACT  the tail convention (two-sided central 95%, lower endpoint, effective
      alpha 2.5%) is applied consistently at committed call sites:
      evidence_pipeline._edge_stats · research_evaluation ·
      research_pipeline · claim_stats._bootstrap_ci ·
      event_qualification_statistics.
FACT  consumers: Certification (canonical_certification_path;
      candidate_authorization_adapter `ci_low_bps >= min_edge_bps`),
      EvidencePackage (net_ci_low_bps), decision economics
      (canonical_expected_economics), decision confidence
      (`strength = ci_low_bps / 22`, scale_refs {"cert_bar_bps": "22",
      "cert_n": "50"}).
FACT  there is no single named `C1` symbol; the convention is canonical by
      repetition, with the multiplier written inline at each site.
```

### 9.2 B — tail semantics vs construction

```text
tail convention  = which tail, and how much of it (central 95%, lower endpoint,
                   effective alpha 2.5%)
construction     = how the endpoint is computed
                   normal     : mean - 1.96 * SE
                   percentile : quantile(0.025)
Both can share the same tail convention without being the same estimator.
```

### 9.3 C / D — legality

| Candidate | Legality | Reason |
|---|---|---|
| **confirm the existing C1 tail convention** | **ELIGIBLE** | the convention already exists at committed sites and is consumed by Certification; confirming it creates nothing new |
| **name the CI construction for the chosen family** | **ELIGIBLE_WITH_CONDITION** | condition: the contract must state which construction carries C1 (normal approximation or percentile). This is a declaration, not a new identity; no `C1` symbol is created or renamed |
| **change the tail convention** (e.g. a one-sided 95% bound at alpha 5%) | **BLOCKED** | it would loosen a governance-locked gate and change CLOSED semantics (constitution §C; FORBIDDEN-SHORTCUTS #6) |
| **create or rename a C1 identity** | **BLOCKED** | would create a new identity object, forbidden by this phase |

---

## 10. Multiplicity Cross-Constraint

```text
FACT  claim plane — multiplicity = MULTIPLE-TESTING CORRECTION
      (application/multiplicity_governance.py :: evaluate_multiplicity)
          tests_conducted <= 1                     -> NOT_REQUIRED
          tests_conducted  > 1, no declared method -> BLOCKED,
                                                      correction_required = True
          the correction METHOD is OPEN and never chosen by code
FACT  precedent M1-A (application/directional_claim.py ::
      directional_family_multiplicity) records
          tests_conducted = 2 · enumerated_attempt_count = 1
          correction_method = "holm-bonferroni"
          one_sided_p_value + holm_step_down
      and it belongs to the DIRECTIONAL_RETURN (A2) claim family.
FACT  H03's own existing criterion artifact
      data/foundation_runs/vs02b-h03/criterion/multiplicity.json declares
          stats.m = 1 · method "holm-bonferroni" · correction_factor 1.0,
          note "Single hypothesis: Holm correction vacuous (factor 1.0)"
      and data/foundation_runs/vs02b-h03/claim/qualification.json records
          criterion_results.multiplicity = "PASS".
FACT  event plane — multiplicity = AGGREGATION COMPLETENESS
      (application/event_qualification_verdict.py :: build_criterion_results maps
       oos <- Long · replication <- Short ·
       robustness <- stability availability ·
       multiplicity <- aggregation completeness = PASS when both directions ran).
```

```text
Answers to the cross-constraint questions:
  1. which semantic already belongs to H03?
     The existing claim-plane criterion artifact declares m = 1 with
     holm-bonferroni applied vacuously (FACT) — a single-population reading.
  2. which is only another hypothesis's precedent?
     M1-A is the DIRECTIONAL_RETURN (A2) family's declared method (FACT).
  3. is a Human Decision required?
     YES (BLOCKER): under HD-1 = B there are two tested directions, so
     tests_conducted = 2, correction_required = True, and the existing m = 1
     declaration becomes false. It must be RE-DECLARED, not edited — the artifact
     is a hashed criterion artifact referenced by claim/qualification.json.
  4. are there two same-named, differently-meaning multiplicities?  YES (FACT).

INFERENCE  per FORBIDDEN-SHORTCUTS #6 / #8 and the anti-drift evidence hierarchy,
neither plane's semantics may be selected silently by the agent.

FINAL  multiplicity governance for H03 = ELIGIBLE_WITH_CONDITION — condition:
       a Human declaration of (a) which plane's meaning governs, (b) the
       correction method for m = 2, and (c) the criterion artifact re-declaration.
       M1-A is NOT inherited automatically.
```

---

## 11. Decision Dependency Graph

```text
                         HD-2  inference family
                           |
                           | determines which parameter set is required
                           v
                         HD-3  parameters
                           |
                           | bootstrap families (F2 / F3) require a seed discipline
                           v
                         HD-4  seed discipline         [NOT_APPLICABLE for F1]
                           |
                           | may constrain the interval construction
                           v
                         HD-5  small-sample / critical-value treatment
                           |
                           | the parameter set must be carried and frozen
                           v
                         HD-6  LOCK carrier
                           |
                           | must be compatible with the declared tail semantics
                           v
                         HD-7  C1 confirmation + named construction

   cross-cutting, not sequential:
       MULTIPLICITY (claim plane vs event plane) constrains HD-2 and HD-6 and must
       be resolved before measurement, because it changes how many tests the
       contract declares.
```

| Node | Independent? | Depends on | Blocked until |
|---|---|---|---|
| HD-2 | **independent** (the root) | — | nothing (F4 is separately BLOCKED on its own definition gap) |
| HD-3 | dependent | HD-2 | HD-2 decided (a parameter set exists only for a family) |
| HD-4 | dependent for F2 / F3; NOT_APPLICABLE for F1 | HD-2 | HD-2 selects a bootstrap family |
| HD-5 | partially dependent | HD-2 (some corrections exist only for bootstrap families); independent for "none" | HD-2 |
| HD-6 | dependent | HD-1 … HD-5 (it carries their outcome) | HD-2 … HD-5 |
| HD-7 | partly independent | independent for the tail convention; dependent for the construction, which must name what the chosen family uses | HD-2 for the construction half |
| Multiplicity | **independent of HD-2**, and a BLOCKER for HD-6 | HD-1 = B (already fixed) | a Human declaration |

```text
Worked shape (no answers filled in):
    HD-2 = F2  ->  HD-3 must define L / R / seed / tail
              ->  HD-4 must define the seed discipline
              ->  HD-6 must carry F2 + L + R + seed + tail
The same shape applies to F1 (kernel / bandwidth in place of L / R) and to F3
(mean block length in place of L).
```

---

## 12. Human Decision Boundary

```text
Codex can establish (and did, in this report):
    legality · compatibility · implementation consequence ·
    statistical consequence · governance consequence · missing prerequisite

Human must establish:
    method selection (HD-2) · parameter selection (HD-3) ·
    seed discipline selection (HD-4) · correction selection (HD-5) ·
    carrier selection (HD-6) · final C1 wording (HD-7) ·
    multiplicity declaration (cross-cutting)
```

| Item | Status | Why |
|---|---|---|
| `HD-1 = B` and the observation semantics (EVENT, h = 9, ALLOW, E1, 17 bps, 22 bps, the C1 tail convention) | **ALREADY DETERMINED** | fixed by Human decisions in force; not re-opened and not re-selectable |
| measurement floor 10 / certification gate 50 | **ALREADY DETERMINED** | governance-locked (`config/governance.yaml` + `config_invariant`); changing them is BLOCKED |
| F4's admissibility | **ALREADY DETERMINED as BLOCKED** | no mathematical definition exists, and authoring it is a STOP condition |
| HD-6 Option A and Option C | **ALREADY DETERMINED as BLOCKED** | tabulated in 8.2 / 8.5 from artifacts and contracts |
| HD-2 family · HD-3 values · HD-4 precedent · HD-5 correction · HD-6 carrier form · HD-7 construction wording · multiplicity declaration | **HUMAN DECISION REQUIRED** | no CLOSED semantic determines them uniquely |

---

## 13. Forbidden / Blocked Candidates (consolidated)

| Blocked candidate | Reason |
|---|---|
| HD-2 F4 overlap-specific analytic variance | no mathematical definition exists anywhere in the repository; authoring it is a STOP condition |
| HD-2 any family justified by "code already exists" | FORBIDDEN-SHORTCUTS #15 — code existence is not a verified path; the existing circular core is a different variant with a hardcoded rule and is excluded as H03's method |
| HD-3 "try several parameter values and keep the favourable result" | post-hoc selection; the C1 lower endpoint moves with these parameters |
| HD-3 "increase R until the result stabilises into the desired shape" | R is Monte-Carlo precision, not identification |
| HD-4 a seed that is neither recorded nor derived, chosen after seeing the interval | post-hoc freedom; identity-independent |
| HD-5 "decide the correction after seeing the CI" | post-hoc selection |
| HD-5 a one-sided 95% bound (alpha 5%) presented as a "correction" | changes CLOSED tail semantics and loosens a governance-locked gate |
| HD-6 A — extend `evaluation_contract.json` in place | the binding is a label hash with no mutation protection; the carrier cannot detect a parameter change |
| HD-6 C — reuse `event-qualification-policy-v1` | exact-match validation rejects unknown keys; extending it modifies a CLOSED policy artifact |
| HD-6 C — reuse `MeasurementQualificationThreshold` | measurement-plane-only by its own contract; recorded STOP condition |
| HD-6 C — reuse the `ResearchUnit` identity payload | changing the payload changes the unit identity; identity change is forbidden |
| HD-7 renaming C1 or creating a new C1 identity | a new identity object, forbidden |
| multiplicity: silently inheriting M1-A's Holm-Bonferroni | precedent is not inheritance; existing semantics require a declared method per family |
| any candidate requiring a change to 22 / 17 / n >= 50 / net > 0 | constitution §C; FORBIDDEN-SHORTCUTS #6 |

---

## 14. Eligible Candidate Set (no ordering)

```text
ELIGIBLE set
    HD-7  confirm the existing C1 tail convention

ELIGIBLE_WITH_CONDITION set
    HD-2  F1 HAC / Newey-West
    HD-2  F2 Moving Block Bootstrap
    HD-2  F3 Stationary Bootstrap
    HD-3  the parameter sets for F1 / F2 / F3
    HD-4  P1 / P2 / P3 / P4 / P5  (each with its own stated condition)
    HD-5  none / t-quantile / other declared correction
    HD-6  B standalone statistical contract (non-identity artifact)
    HD-7  name the CI construction
    --    multiplicity: a Human-declared method for m = 2

NOT_APPLICABLE set
    HD-3  parameters of F4 (F4 itself is BLOCKED)
    HD-4  seed discipline for F1 (HAC has no RNG)
    HD-6  C reuse of EvidencePackage / QualificationResult / RunManifest

BLOCKED set
    HD-2 F4 · HD-6 A · HD-6 C · HD-7 change
    every post-hoc parameter / seed / correction selection
```

---

## 15. Engineering Consequence

```text
FACT  a production implementation of F1 / F2 / F3 is TYPE D (research-only
      implementation) and therefore requires an existing-class Human Gate.
FACT  the architecture-boundary check (severity BLOCK) forbids only
      contracts -> layer* , research-prediction layers -> layer5_execution ,
      cli -> layer5_execution. A new inference module under `application/` or
      `layer7_evolution/` importing numerics does not create a new violation.
FACT  the coverage-enforcement check (severity BLOCK) ties the repository
      coverage configuration to config/governance.yaml, so new modules must
      satisfy the existing coverage gate.
FACT  the Frozen Zone paths are unrelated to any candidate reviewed here, so no
      TYPE G change is required by HD-2 … HD-7.
INFERENCE
      the implementation phase, if approved, would consist of:
        one inference module per selected family + tests + coverage,
        one declared parameter set,
        one seed discipline,
        one carrier artifact with overwrite protection,
        one multiplicity declaration,
      and NOTHING touching execution, frozen paths, thresholds or identities.
```

---

## 16. STOP / Boundary

```text
FACT (verified read-only in this phase):
    Code            = ZERO-DIFF
    Measurement     = NOT RUN
    CI              = NOT RUN
    22 bps compare  = NOT RUN
    Contract lock   = NOT DONE
    Orders          = ZERO
    Commit          = NOT DONE
    Push            = NOT DONE
    Frozen Zone     = ZERO-DIFF
```

```text
STOP conditions checked against this phase's list. None was triggered BY the
review; three items are REPORTED as BLOCKERs for the next step:

  (i)   HD-6 Option A cannot be adopted: the existing carrier has no mutation
        protection (8.2). This requires a carrier decision, not a STOP of this
        review.
  (ii)  The directional contract identity mismatch (749d85dd… referenced and
        recorded as verified, versus 1fe65b3d… on disk) is a CONTRACT DRIFT
        finding. Anti-drift §3 requires escalation, and the KNOWN-AMBIGUITIES
        rule requires REGISTER -> STOP -> REQUEST DECISION. Registration is a
        governance write, which this phase does not perform; it is recorded here
        as a required Human action.
  (iii) Multiplicity for m = 2 has no declared method, so the existing semantics
        leave it BLOCKED. This is a BLOCKER for HD-6, not for this review.

No CLOSED governance was modified, no new Human Gate was created, no new identity
namespace was created, no threshold was touched, HD-1 was not changed, and no
mathematical definition was authored for F4.
```

```text
Artefact added   : H03-HD2-HD7-CANDIDATE-LEGALITY.md (this file)
Left unchanged   : H03-HD2-HD7-DECISION-SUPPORT.md,
                   H03-HUMAN-STATISTICAL-DESIGN-DECISION-SURFACE.md and its
                   Appendix A, every other file in
                   docs/system-reconstruction/18-22bps-statistical-decision/,
                   and all production code
```

---

## 17. Pre-Decision Checklist

| Decision | Candidate | Legal? | Condition | Human decision required? | Implementation impact |
|---|---|---|---|---|---|
| HD-2 | F1 HAC / Newey-West | ELIGIBLE_WITH_CONDITION | declared formula source; kernel + bandwidth rule pre-locked; TYPE D gate | YES | new module + tests + coverage |
| HD-2 | F2 Moving Block | ELIGIBLE_WITH_CONDITION | block rule pre-locked; R declared as precision; seed discipline; TYPE D gate | YES | new or parameterised module (the circular core hardcodes its rule) |
| HD-2 | F3 Stationary | ELIGIBLE_WITH_CONDITION | mean-block rule + decay assumption declared; R; seed discipline; TYPE D gate | YES | new module + tests + coverage |
| HD-2 | F4 Overlap analytic | **BLOCKED** | needs a mathematical definition that does not exist and must not be authored here | YES (supply or drop the family) | none possible until a formulation exists |
| HD-3 | parameter sets (F1 / F2 / F3) | ELIGIBLE_WITH_CONDITION | values declared and locked before measurement; no post-hoc search | YES | contract fields must exist (HD-6) |
| HD-3 | parameters of F4 | NOT_APPLICABLE | F4 is BLOCKED | no | none |
| HD-3 | "try values, keep the best" | **BLOCKED** | — | no | — |
| HD-4 | P1 / P3 (identity-derived) | ELIGIBLE_WITH_CONDITION | declare the identity parts; P3 binds seed material to the event policy family | YES | reuses an existing seed primitive |
| HD-4 | P2 (window seed) | ELIGIBLE_WITH_CONDITION | declare the base-seed identity | YES | reuses an existing primitive |
| HD-4 | P4 (constant seed) | ELIGIBLE_WITH_CONDITION | record the seed as a contract field; the identity does not determine the CI | YES | none beyond the field |
| HD-4 | P5 (recorded caller seed) | ELIGIBLE_WITH_CONDITION | must be frozen before measurement | YES | none beyond the field |
| HD-5 | none | ELIGIBLE_WITH_CONDITION | declare "no correction" explicitly; record the asymptotic assumption | YES | none |
| HD-5 | t-quantile | ELIGIBLE_WITH_CONDITION | declare the df convention; TYPE C/D gate; stricter lower endpoint | YES | small addition to the estimator |
| HD-5 | other (BCa / studentised) | ELIGIBLE_WITH_CONDITION | name the formulation; declare; TYPE D gate | YES | additional estimator + tests |
| HD-5 | decide after seeing the CI | **BLOCKED** | — | no | — |
| HD-6 | A extend the existing contract | **BLOCKED** | label-hash binding gives no mutation protection | YES (to select an alternative) | none |
| HD-6 | B standalone artifact | ELIGIBLE_WITH_CONDITION | non-identity artifact; fingerprint in an existing ref field; overwrite protection; TYPE C gate + Change Ledger | YES | new producer / validator / consumer |
| HD-6 | C reuse an existing artifact | **BLOCKED** | every reuse path changes CLOSED policy semantics or an identity | YES | none |
| HD-7 | existing C1 tail convention | ELIGIBLE | none — confirmation only | YES (confirmation wording) | none |
| HD-7 | name the CI construction | ELIGIBLE_WITH_CONDITION | state normal-approximation or percentile explicitly | YES | none |
| HD-7 | change the tail convention | **BLOCKED** | loosens a governance-locked gate | no | — |
| — | multiplicity method for m = 2 | ELIGIBLE_WITH_CONDITION | declare which plane's meaning governs and the correction method; re-declare the criterion artifact | YES | new declaration artifact |

```text
HD-2 = OPEN   HD-3 = OPEN   HD-4 = OPEN
HD-5 = OPEN   HD-6 = OPEN   HD-7 = OPEN
```

```text
STOP.
```
