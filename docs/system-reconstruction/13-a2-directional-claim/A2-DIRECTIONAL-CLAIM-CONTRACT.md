# A2 — Directional Return Claim Contract (PROPOSED)

> **Approval state (2026-09-30):** the approval record for this workline is
> `A2-DIRECTIONAL-CLAIM-APPROVAL.md` in this directory. **This document remains
> the PROPOSED contract body and is NOT adopted.** Only the governance-level
> items listed in the approval record (A1 = B, type existence, integration
> boundary, identity reuse, plane separation) are approved; every statistical
> and criterion item below stays `HUMAN DECISION REQUIRED`.
>
> **Type:** Semantic design / Human-decision preparation. **NOT** an adopted
> contract, **NOT** an implementation plan.
> **Baseline:** `master` @ `1c2b07bc8df15120452469f19beca3a50f01e157` (`1c2b07b`),
> 2026-09-30. Frozen Zone ZERO-DIFF.
> **Scope this task:** read-only audit + one design document. No source, test,
> governance, contract, config or Frozen Zone change. No commit, no push.
>
> **Label discipline used throughout:**
> `FACT` = read from current code/governance · `PROPOSED` = design candidate,
> not adopted · `HUMAN DECISION REQUIRED` = Codex must not choose ·
> `UNKNOWN` = not determinable from current evidence · `GAP` = missing piece.

---

## 1. A1 Decision (input baseline)

**A1 = B** (Human decision, recorded via the A2 command, 2026-09-30):

> SigForge formally supports a **Directional Return Claim**, defined as a Claim
> type **independent of the existing IC Claim**. `RESEARCH_OOS_EDGE` keeps
> Research Evidence semantics — it is not converted to IC, not to ExecutionTruth,
> not to EconomicSample. The Directional Claim enters the **existing Claim Plane**
> to produce a Claim Verdict, which the **existing Qualification producer**
> consumes.

This document takes A1 = B as its baseline and does not re-litigate it (STOP-1).
A2 itself remains **unapproved**: the contract below is a proposal for the next
Human decision.

> **Materialization note:** as of `1c2b07b` there is **no** `CHANGE-LEDGER` row,
> ADR or governance artifact for A1. A1 is a Human instruction carried by the A2
> command. Closing that gap (materializing A1 + any A2 approval) is itself a
> Human decision, listed in §17.

---

## 2. Executive Summary

1. Everything A1 needs already exists as **machinery**: a measured directional
   statistic, a run-bound evidence identity, a content-addressed verdict shape,
   and a Qualification producer that aggregates a claim status plus four
   criteria. `FACT`.
2. What does **not** exist is any **adopted semantic** that says what a
   directional claim *asserts*, over what sample unit, across what OOS boundary,
   under which dependence assumption, with which minimum `n`, and with which
   robustness/replication/multiplicity meaning. `GAP`.
3. The single most important finding: the existing `RESEARCH_OOS_EDGE` envelope
   already carries a **Certification-plane** boolean
   (`AlphaEvidence.certified = evidence_gate_passed = ci_low >= 22.0 bps`).
   A Directional Claim must **not** inherit that flag as its criterion
   (this is the "do not copy 22 bps" hazard in practice).
4. The second: the canonical RUN measurement path has **no train / validation /
   OOS partition and no overlap handling**; "OOS" is currently a run-scoped
   labelling convention, not a governed inference boundary. `GAP`.
5. The existing `oos / robustness / replication / multiplicity` criterion
   artifacts are **run-defined, LONG-side-only, same-dataset** statistics
   verified only by existence + sha256. They are not directional-claim
   semantics and must not be presented as such. `FACT`.
6. **Conclusion:** A2 is ready to be decided, not ready to be implemented.
   No STOP condition was triggered by the audit itself; the open items are
   Human-owned semantics, enumerated in §17 and summarized in the Decision
   Matrix (§21).

```text
A2 STATUS = READY FOR HUMAN DECISION
```

---

## 3. Existing Claim Plane (FACT)

| Element | Current fact | Source |
|---|---|---|
| `ClaimSubmission` | Frozen dataclass: `hypothesis_id`, `claim_type ∈ {per_regime, all, cross_regime, falsified}`, `data_cutoff`, `window_end`, `universe_version`, `fingerprint`, `panel_db`, label provenance, `cycle_db`, `window_days=210`, `seed` | `layer7_evolution/alpha/claim_evidence.py:36-60` |
| `load_claim_evidence` | Reads measured `kind='alpha_validation'` ledger rows; requires resolvable trace IDs, real universe contract + fingerprint match, panel ≥ 10 symbols / ≥ 210 timestamps, `factor_id`, regime label provenance | `claim_evidence.py:89-222` |
| `evaluate_claim` | READ-ONLY `(ClaimSubmission, EvaluationLedger) → ClaimVerdict`; resolves real cycle boundaries, partitions evidence, checks per-cycle measurement-window independence, computes per-cycle IC window statistics, AND-gates the windows | `claim_verdict.py:92-328` |
| `ClaimStatus` | `Literal["CLAIMED","NOT_CLAIMED","INSUFFICIENT","FALSIFIED"]` | `claim_verdict.py:52` |
| `ClaimVerdict` | `hypothesis_id`, `status`, `reason`, `detail`, `evidence_count`, `complete_windows`, `windows`, `cycles`, `provenance_fingerprint`, `submission`, `generated_at`, plus `hr_c2` statement | `claim_verdict.py:61-89` |
| Claim thresholds | ≥ 200 valid IC observations per qualifying OOS cycle × ≥ 3 cycles (B2/B3, D-1) | `2026-09-research-qualification-and-planes.md`; `KNOWN-AMBIGUITIES.md` (D-1) |
| `QualificationResult` | `research_unit_ref`, `research_unit_identity_sha256`, `research_unit_lock_sha256`, `hypothesis_ref`, `evaluation_contract_ref`, `claim_verdict_fingerprint`, `claim_status` (incl. `NOT_APPLICABLE`), `criterion_artifacts`, `criterion_results`, `qualification_status ∈ {NOT_RUN, QUALIFIED, NOT_QUALIFIED, INSUFFICIENT}`, `evidence_refs`, `producer_identity`, `produced_at_utc`, `rules_version_ref` | `contracts/qualification_result.py:51-92` |
| `build_qualification_result` | Accepts only `claim_status ∈ {CLAIMED, NOT_CLAIMED, INSUFFICIENT, FALSIFIED}`; `QUALIFIED` ⇔ `CLAIMED ∧ 4/4 criteria PASS ∧ lock present`; missing artifact → `NOT_RUN`; sha256 mismatch → `FAIL`; no semantic inspection of the artifact contents | `application/qualification_result_producer.py:39-104` |
| `QUALIFICATION_CRITERIA` | `("oos", "robustness", "replication", "multiplicity")` — existence + integrity only | `contracts/qualification_result.py:34-38` |
| Verifier tolerance | `QUALIFIED` accepted with `claim_status ∈ {CLAIMED, NOT_APPLICABLE}` | `application/qualification_result_verifier.py:59-69` |

**What the Claim Plane does *not* have (FACT):** no claim-type/plane discriminator
in `QualificationResult`; no directional evidence loader; no non-IC submission
binding; no adopted statement of what a non-IC claim means.

---

## 4. Directional Evidence Semantics (FACT)

### 4.1 Producer and type

| Item | Fact | Source |
|---|---|---|
| Evidence type | `EVIDENCE_TYPE_DECLARED = "RESEARCH_OOS_EDGE"` | `canonical_research_measurement.py:44`; `research_foundation_run.py:84` |
| Envelope | `AlphaEvidence` (`edge_bps`, `gross_edge_bps`, `tca_bps`, `net_edge_bps`, `ci_low`, `ci_high`, `sample_count`, `certified`, `evidence_gate_passed`, `evidence_type`, `derivation`, `provenance`, `evidence_fingerprints`) | `alpha/evidence_envelope.py` |
| Record → envelope | `validate_alpha_evidence(record, hypothesis_id, tca_bps=…)` re-derives the edge from `window_returns` and attaches a validation trace id | `alpha/evidence_validation.py` |
| Identity | `EvidenceIdentityV1` binds run/run-fingerprint, sequence id+fingerprint, `research_unit_ref`, `lock_sha256`, dataset identity fingerprint, hypothesis identity fingerprint, `evidence_type`, `horizon`, `sample_n`, `validation_trace_ids` | `contracts/evidence_identity.py:22-40` |
| Directional builder | `build_directional_evidence(points, direction=±1, run, dataset_ref, hypothesis_id, horizon_bars, cost_bps)` — one direction per call; trace fingerprint binds `direction` and `horizon_bars` | `canonical_research_measurement.py:260-339` |
| Event measurement | `measure_event_direction_oos` — enters at the bar **after** the signal bar, measures `horizon_bars` from entry, drops events without enough future bars | `canonical_research_measurement.py:180-229` |
| Bar-scan measurement | `measure_oos` — a point for **every** bar from `ma_slow` to `len−horizon`; `raw_prob = 1.0` if fast>slow else `0.0` | `canonical_research_measurement.py:75-113` |

### 4.2 The measured statistic (FACT)

```text
edge_bps        = mean(returns_bps) − cost_bps
SE              = stdev(returns_bps) / sqrt(n)          (sample stdev, n−1)
confidence_interval = edge ± 1.96 · SE                  (95%, normal approx)
gross_edge_bps  = mean(returns_bps)
```

Source: `alpha/evidence_pipeline.py:294-320` (`_edge_stats`). The Claim Plane's
per-cycle IC statistics (`window_claim_stats`, bootstrap CI) are a **different**
statistic and are not used here.

### 4.3 Two hazards inside the existing evidence (FACT)

1. **Certification bar leaks into the research envelope.** `build_directional_evidence`
   calls `validate_alpha_evidence(..., tca_bps=cost_bps)` with the default
   `min_edge_bps = PRODUCTION_MIN_EDGE_BPS = 22.0`. Therefore
   `AlphaEvidence.certified` / `evidence_gate_passed` = `ci_low >= 22.0 bps` —
   the **Certification** threshold computed inside `RESEARCH_OOS_EDGE`.
   It is not a claim criterion.
2. **Direction is model-derived, not declared.** `compute_measured_edge` splits on
   `raw_prob > 0.5` (long) vs `<= 0.5` (short). Direction is a property of the
   producer's rule, not of an adopted claim proposition.

### 4.4 `n` and dependence (FACT)

- `sample_n` = `len(window_returns)` and is mirrored into `EvidenceIdentityV1.sample_n`.
- Bar-scan path: one point per bar ⇒ **adjacent points overlap** (each forward
  window is `horizon_bars` long, default 6).
- Event path: one point per same-direction crossover event; events closer than
  `horizon_bars` also overlap.
- **No overlap removal anywhere.** `_edge_stats` treats the returns as i.i.d.
  (`stdev/sqrt(n)` + 1.96). The canonical RUN path applies **no purge/embargo**
  (`run_walkforward_oos` with `purge_gap` lives in the separate model-based
  `evidence_pipeline` path, not in the canonical measurement path).

---

## 5. Proposed Directional Claim Contract

> **PROPOSED — NOT ADOPTED.** Every field below is a design candidate awaiting
> the Human decisions in §17. Nothing here may be cited as adopted semantics.

### 5.1 Shape

```text
DirectionalClaimSubmission (PROPOSED)
  claim_type        = DIRECTIONAL_RETURN          # discriminator, additive
  hypothesis_ref    : same namespace as ClaimSubmission.hypothesis_id
  direction         : +1 (LONG) | -1 (SHORT)      # one direction per claim
  research_run_ref  : ResearchRun.research_run_id
  evidence_ref      : EvidenceIdentityV1 (evidence_type = RESEARCH_OOS_EDGE)
  evidence_trace_ids: tuple  (binds direction + horizon)
  data_cutoff       : same semantics as ClaimSubmission.data_cutoff
  window_end        : same semantics as ClaimSubmission.window_end
  horizon_bars      : int
  cost_basis        : research modeled cost (CONSERVATIVE_MODEL), never realized
  evaluation_contract_ref : unit/frozen evaluation contract

DirectionalClaimVerdict (PROPOSED)
  status      ∈ {CLAIMED, NOT_CLAIMED, INSUFFICIENT, FALSIFIED}
  reason / detail / statistics / evidence provenance
  claim_verdict_fingerprint = sha256(canonical_json(verdict payload))
```

### 5.2 Proposition (PROPOSED, selection = HUMAN DECISION REQUIRED)

```text
"For the declared ResearchRun, hypothesis H, direction D and horizon h,
 the OOS population of direction-D forward-return observations carries a
 <CRITERION> at the declared research cost basis."
```

where `<CRITERION>` is one of the candidates in the table below. The **object**
(`ResearchRun`-bound direction-D forward returns), **direction** (D),
**observation** (one forward return over `h` bars), **statistic**
(`_edge_stats` net edge and/or its interval), **time boundary** (the run's
declared window) and **conditions** (cost basis, minimum `n`, dependence
treatment) are the fields a Human must freeze; only the *shape* above is
proposed here.

| Candidate criterion | Meaning | Conservative? |
|---|---|---|
| `mean(returns_bps) > cost_bps` | gross mean clears modeled cost | weakest |
| `edge_bps > 0` **and** `ci_low > 0` | point estimate and interval lower bound both positive | medium |
| `edge_bps > 0` **and** `ci_low >= T` for a declared research `T` | adds a research margin | strongest, needs a Human-chosen `T` |

> The 22 bps Certification bar must **not** be used as `T` (STOP-6). No `T` is
> proposed here.

---

## 6. Field / Identity Mapping

| Directional Claim concept | Existing source | Status |
|---|---|---|
| claim type | `ClaimSubmission.claim_type` (values `per_regime/all/cross_regime/falsified`) | `FACT` for IC · **GAP** — no directional value |
| proposition | — (no adopted non-IC proposition exists) | `UNKNOWN` → `HUMAN DECISION REQUIRED` |
| hypothesis | `ClaimSubmission.hypothesis_id`; `HypothesisRegistry`; `EvidenceIdentityV1.hypothesis_identity_fingerprint` | `FACT` (reusable) |
| direction | `build_directional_evidence(direction=±1)`; trace fingerprint; **not** a field of `AlphaEvidence` | `FACT` (trace-bound) · **GAP** — not a first-class claim field |
| statistic | `evidence_pipeline._edge_stats` → `edge_bps`, `gross_edge_bps`, `confidence_interval` | `FACT` for measurement · `HUMAN DECISION REQUIRED` as *claim* statistic |
| sample unit | `len(window_returns)` / `OosPoint` forward returns over `horizon_bars` | `FACT` (counts observations) · `UNKNOWN` (independence) |
| `n` | `AlphaEvidence.sample_count`; `EvidenceIdentityV1.sample_n` | `FACT` |
| CI | `AlphaEvidence.ci_low/ci_high` (95%, normal approx, i.i.d.) | `FACT` as metadata · `HUMAN DECISION REQUIRED` as criterion |
| OOS boundary | `ResearchRun` (`data_cutoff`/`window_end` analogue), `DatasetIdentity`, `ReplayManifest`; **no train/val/OOS partition in the canonical path** | **GAP** |
| dataset | `DatasetIdentity.dataset_identity_fingerprint`; `EvidenceIdentityV1.dataset_identity_fingerprint` | `FACT` |
| evidence | `EvidenceIdentityV1` (`evidence_type=RESEARCH_OOS_EDGE`) | `FACT` |
| robustness | `criterion/robustness.json` (`regime-sliced-edge-v1`, LONG-only, 22 bps internal) | `FACT` as artifact · **UNAVAILABLE** as directional semantics |
| replication | `criterion/replication.json` (`cycle-agreement-v1`, same dataset, thirds) | `FACT` as artifact · **UNAVAILABLE** as independent replication |
| multiplicity | `criterion/multiplicity.json` (`m=1`, Holm vacuous); `multiplicity_governance.evaluate_multiplicity` | `FACT` · `HUMAN DECISION REQUIRED` if m>1 |
| lifecycle | `ClaimStatus` + `evaluate_claim` mapping | `FACT` (reusable) |
| Qualification mapping | `QualificationResult.claim_status` + `claim_verdict_fingerprint` | `FACT` · **CONTRACT GAP** — no type/plane discriminator |
| claim identity | verdict content fingerprint (`sha256(canonical json)`), used as `claim_verdict_fingerprint` | `FACT` · **no new namespace required** |

**Identity verdict:** the existing identity objects (`ResearchRun.research_run_id`,
`EvidenceIdentityV1`, validation trace ids, verdict content fingerprint) are
sufficient to *identify* a Directional Claim. The gap is **submission binding
fields**, not identity. No `DirectionalClaimId` is proposed or permitted
(STOP-5).

---

## 7. Statistical Semantics (A2-2, A2-9)

| Question | Answer at HEAD |
|---|---|
| Primary statistic available | `edge_bps = mean(returns_bps) − cost_bps` (`_edge_stats`) | `FACT` |
| Interval | `edge ± 1.96·SE`, `SE = stdev/sqrt(n)`, sample stdev, i.i.d. assumption | `FACT` |
| Semantic owner of the statistic | the **research measurement** (`evidence_pipeline`), not the Claim Plane | `FACT` |
| Is `ci_low` a Claim prerequisite or metadata? | Not specified anywhere | `UNKNOWN` → `HUMAN DECISION REQUIRED` |
| Confidence level | 95% appears as a code constant only, for the *measurement* interval | `FACT` (code) · `HUMAN DECISION REQUIRED` (as claim semantics) |
| Bootstrap IC statistic of the current Claim Plane | `window_claim_stats` (per-cycle, seeded, HG-3) | `FACT` — IC-only, not applicable to directional returns |
| EVQ's circular block bootstrap | exists in non-canonical EVQ | **must not be adopted** (STOP-10) |

**Rule:** do not infer "the field exists ⇒ it is the claim statistic". The
statistic is a legitimate measurement; whether it *is* the claim's test statistic
is a Human proposition decision.

---

## 8. OOS Boundary (A2-5)

| Question | Answer at HEAD |
|---|---|
| Is there a train / validation / OOS partition in the canonical RUN path? | **No.** `measure_oos` applies the rule to the entire admitted series from `ma_slow` onward; `measure_event_direction_oos` selects events from the same series. | `FACT` |
| What does "OOS" currently denote? | a **run-scoped labelling convention** for the measured window, explicitly *not* the governed 35-day OOS windows (criterion artifacts say so verbatim) | `FACT` |
| Where do purge/embargo exist? | `layer2_forecast/training/purged_cv.py` (`walkforward_oos_indices`, `purge_gap`, `embargo_pct`), used by the *separate* model-based `evidence_pipeline.run_walkforward_oos` (purge_gap default 26 > horizon 6) and by `layer7_evolution/alpha/research_evaluation.py` — **not** by the canonical `RESEARCH_OOS_EDGE` measurement | `FACT` |
| How are `ResearchRun` / `ReplayManifest` / `DatasetIdentity` used? | they bind *what data* the run read and *which* run produced the evidence; they do not define a hold-out boundary | `FACT` |
| Re-selection protection | the Claim Plane has `selection_before_cutoff` and freeze-conflict guards; the directional path has **no equivalent** | `GAP` |

⇒ **OOS boundary is `HUMAN DECISION REQUIRED`.** Options include (a) declare the
whole admitted run window as OOS (weakest), (b) require a declared train/OOS
cutoff with the existing `data_cutoff`/`window_end` semantics, (c) require a
purged/embargoed walk-forward with a declared `purge_gap ≥ horizon`. Codex must
not choose.

---

## 9. Direction Semantics (A2-6)

| Question | Answer at HEAD |
|---|---|
| LONG | `direction = +1`; signed so that a profitable long is positive | `FACT` |
| SHORT | `direction = -1`; returns are sign-flipped | `FACT` |
| Are LONG and SHORT distinguishable already? | Yes — the trace fingerprint binds `direction`, so LONG and SHORT produce **different** `EvidenceIdentityV1` values | `FACT` |
| Is `BOTH` a canonical form? | Not in the claim plane. `both` exists only in the MOM-1 direction vocabulary, which is **worktree-only** | `FACT` / `WORKTREE-ONLY` |
| Does `BOTH` mean one proposition or two claims? | Not defined | `UNKNOWN` → `HUMAN DECISION REQUIRED` |
| Multiplicity impact of `BOTH` | if LONG and SHORT are two claims, `tests_conducted > 1` ⇒ correction required (`evaluate_multiplicity`), but the existing `multiplicity.json` asserts `m = 1` | `GAP` |

**PROPOSED:** the contract expresses **one direction per claim**
(`direction ∈ {+1, −1}`), matching the existing producer. `BOTH` is expressed as
**two claims** unless a Human decides otherwise; that choice is explicitly
deferred.

---

## 10. Cost Basis (A2-7)

| Plane | Value / mechanism | Status |
|---|---|---|
| Research cost model | `PRODUCTION_CONSERVATIVE_TCA_BPS = 17.0` (`CONSERVATIVE_MODEL`) | `FACT` |
| Research cost from TCA components | `conservative_tca()` — fee 10 + spread 1.5 + slippage 3 + funding + impact 0.5 + precision 0.5 (= 15.5 + funding), plus a 5 bps statistical buffer for `min_edge_bps` | `FACT` |
| Certification bar | `PRODUCTION_MIN_EDGE_BPS = 22.0`; `DEFAULT_MIN_SAMPLES = 50`; `net > 0` | `FACT` |
| Realized cost | `EconomicSample` — execution-plane truth, unavailable before execution | `FACT` |

**PROPOSED:** a Directional Claim uses the **research modeled** cost basis only.
`Research net edge ≠ ExecutionTruth.net_bps`; `17 bps ≠ realized cost`.
If the claim cannot be established without realized execution cost, that is a
crossing into ExecutionTruth/EconomicSample ⇒ **STOP**.

---

## 11. Minimum Sample (A2-8)

| Number | Plane | Source | Status |
|---|---|---|---|
| `min_samples = 10` | measurement validity floor inside `_edge_stats` / `validate_alpha_evidence` | `evidence_pipeline.py:294-307`; `evidence_validation.py` | `FACT` |
| `n >= 50` | **Certification** | `research_certification.DEFAULT_MIN_SAMPLES`; `config/governance.yaml` | `FACT` |
| `22 bps` | **Certification** | `research_certification.py:114-131` | `FACT` |
| `200` per cycle × `3` cycles | **IC Claim** | B2/B3 + `KNOWN-AMBIGUITIES` D-1 | `FACT` |
| Directional Claim minimum `n` | does not exist | — | `HUMAN DECISION REQUIRED` |

The Certification `n >= 50` must **not** be copied into a Directional Claim
(STOP-6). Codex proposes no number.

---

## 12. Robustness (A2-10)

**Current artifact (`FACT`).** `build_criterion_artifacts` writes
`criterion/robustness.json` with `method = "regime-sliced-edge-v1"` and
`stats.per_regime` = `_edge_stats` per regime label — computed on the
**LONG side only** (`p.raw_prob > 0.5`) and using the 22 bps bar internally.
`build_qualification_result` verifies **existence + sha256 only**; it never reads
the method or the numbers.

| Directional Claim question | Answer |
|---|---|
| What does robustness verify? | Nothing claim-specific today; it is a recorded run-defined slice statistic |
| Is it available for SHORT? | No (LONG-only) |
| Is it available for `BOTH`? | No |
| Is a "PASS" evidence of robustness? | No — it means "a file exists and matches its hash" |

⇒ **Robustness for a Directional Claim = `UNAVAILABLE` as-is** and
`HUMAN DECISION REQUIRED` (object, input, statistic, pass condition, producer).
Do not reuse the existing artifact as if it satisfied a directional claim.

---

## 13. Replication (A2-11)

**Current artifact (`FACT`).** `criterion/replication.json`,
`method = "cycle-agreement-v1"`: the run-chronological thirds of the **same
dataset** are each measured and `all_positive` records whether all three edges are
`> 0`.

| Concept | Does the current artifact provide it? |
|---|---|
| same-dataset stability across sub-periods | yes (per the run-defined method note) |
| independent / separate OOS segment | **no** |
| independent dataset / market / symbol | **no** |

⇒ **Replication semantics for a Directional Claim = `UNKNOWN` →
`HUMAN DECISION REQUIRED`.** The current same-dataset split must not be described
as independent replication.

---

## 14. Multiplicity (A2-12)

**Current facts (`FACT`).**

- `criterion/multiplicity.json` declares `m = 1`, `method = holm-bonferroni`,
  `correction_factor = 1.0`, note "Single hypothesis: Holm correction vacuous".
- `multiplicity_governance.evaluate_multiplicity`: `tests_conducted <= 1` →
  `NOT_REQUIRED`; `> 1` without a declared method → **`BLOCKED`**; a declared
  method → `DECLARED`; adjusted statistics → `COMPUTED`; independent
  verification → `VERIFIED`. The **correction method itself is OPEN** and is
  never chosen by code.
- `build_qualification_result` maps `VERIFIED`/`NOT_REQUIRED` → `PASS`,
  `BLOCKED` → `FAIL`, `DECLARED`/`COMPUTED` → `NOT_RUN`.
- `holm_step_down` and `one_sided_p_value` exist and are usable.

**Consequences for A1 = B.**

| Family actually tested | Multiplicity consequence |
|---|---|
| one direction, one hypothesis, one window | `m = 1`, the existing artifact's claim is true |
| LONG **and** SHORT as two claims | `m ≥ 2` ⇒ the existing `m = 1` artifact becomes **false** |
| multiple hypotheses / windows / regimes / parameterizations | `m > 1` ⇒ a declared correction is required or the criterion is `BLOCKED` |

⇒ **Multiplicity semantics for a Directional Claim = `HUMAN DECISION REQUIRED`**
(test family definition + declared correction method). Codex proposes no method.

---

## 15. Claim Lifecycle (A2-13)

**Existing mapping (`FACT`, `evaluate_claim`):**

| Situation | Current status |
|---|---|
| all windows pass, and lifecycle + submission are recorded | `CLAIMED` |
| every window is falsified | `FALSIFIED` |
| insufficient evidence (missing trace/universe/panel/factor/sample/cycles) | `INSUFFICIENT` |
| any other gate failure (e.g. freeze conflict, non-independent windows, duplicate runs, terminal hypothesis) | `NOT_CLAIMED` |

**PROPOSED mapping for the Directional Claim** (to be confirmed by the Human):

```text
证据不足 / insufficient evidence  → INSUFFICIENT   (never a PASS)
统计不支持 / criterion not met     → NOT_CLAIMED   (evaluated, not sufficient)
明确被证伪 / falsification met     → FALSIFIED
```

The **falsification condition** for a directional claim is a Human decision
(the H03 registry's `invalidation_condition` is an H03-specific string and is not
a general contract).

---

## 16. Claim → Qualification Mapping (A2-15)

| Element | Current behaviour | Reusable for a Directional Claim? |
|---|---|---|
| `claim_status` | carried into `QualificationResult`; `INSUFFICIENT` → `INSUFFICIENT`; `CLAIMED` + 4/4 PASS + lock → `QUALIFIED`; else `NOT_QUALIFIED` | yes, unchanged |
| `claim_verdict_fingerprint` | `sha256(canonical json of the verdict)` | yes, unchanged |
| `evaluation_contract_ref` | non-empty string reference | yes |
| `criterion_results` | `PASS/FAIL/NOT_RUN` per `oos/robustness/replication/multiplicity` | yes |
| `research_unit_lock_sha256` | required non-empty for `QUALIFIED` | yes (whatever the run binds) |
| **claim type / plane discriminator** | **absent** | **no** → `CONTRACT GAP` |

**CONTRACT GAP.** A `QualificationResult` produced from an IC verdict and one
produced from a Directional verdict are **shape-identical**. Nothing in the
current contract records which claim type produced the qualification, and the
generic verifier additionally tolerates `NOT_APPLICABLE` for `QUALIFIED`
(`qualification_result_verifier.py:59-69`) — drift that already exists and is
relied on by the non-canonical EVQ producer.

**Minimal contract change proposed for Human decision (not implemented):** add
one immutable, non-identity-bearing reference recording the claim type (or an
explicit typed Claim reference) to `QualificationResult`, so IC and Directional
qualifications cannot be confused downstream. Alternatives (a new field vs
carrying the type inside `evaluation_contract_ref` vs an explicit typed verdict
reference) are for the Human to choose. No code is changed in A2.

---

## 17. H03 Boundary

- H03 remains `HOLD / CONFLICTED` (see `19-human-decision-package` §7): no
  tracked Research Unit Admission/LOCK, `H03-direct-no-unit` marker, ignored
  `h03-v1` / `h03-v1b` runs sharing one run id, untracked freeze draft. `FACT`.
- **The proposed contract is H03-agnostic.** It binds whatever
  `ResearchRun.research_unit_ref` / `lock_sha256` / hypothesis identity the run
  carries; it does not require H03's identity to be resolved, and it does not
  resolve it (STOP-9).
- H03 appears in this document **only** as the motivating example and as the
  source of the measured example values (`n = 497`, `net −3.933 bps`,
  `ci_low −14.895 bps` from the VS-02B real run). Those are factual inputs, not
  contract parameters.

---

## 18. EVQ Boundary

- EVQ is `CODE EXISTS` at HEAD but `GOVERNANCE ADOPTION UNRESOLVED`: its
  `HUMAN_DECISION_REF = "event-qualification-human-policy-decision-2026-09-29"`
  has no matching artifact, ledger row or ADR, and the same-dated design draft
  states its HD values are UNSET. `FACT`.
- Therefore EVQ is cited here **only** as an existing prototype. Its
  `min_n_per_direction = 50`, `min_net_bps = 0`, `bootstrap_r_min = 2000`,
  `aggregation = AND`, criterion mappings (`oos ← Long`,
  `replication ← Short`, `robustness ← diagnostic recorded`,
  `multiplicity ← both ran`) and its `claim_status = "NOT_APPLICABLE"` result are
  **not** adopted semantics and are **not** copied into this contract. `FACT`.
- If a Directional Claim could only be defined by first adopting EVQ, that is
  STOP-10. It is not the case: the contract above is derivable from the canonical
  measurement + Claim Plane machinery without EVQ.

---

## 19. Open Human Decisions

| # | Decision | Why Human | Blocking |
|---|---|---|---|
| H-A2-1 | Materialize A1 = B (governance artifact + Change Ledger row) | A1 exists only as an instruction; governance has no record | governance |
| H-A2-2 | Proposition criterion (`mean>cost` / `edge>0 ∧ ci_low>0` / `edge>0 ∧ ci_low≥T`) | defines what the claim asserts | Claim verdict |
| H-A2-3 | Primary statistic + whether the interval is a criterion or metadata | selects the test statistic | Claim verdict |
| H-A2-4 | Sample unit and the meaning of `n` | observations vs independent samples | evidence binding |
| H-A2-5 | Overlap / dependence treatment | changes inference validity; no method exists today | statistics |
| H-A2-6 | OOS boundary (whole window vs declared cutoff vs purged walk-forward) | determines what "OOS" means | Claim verdict |
| H-A2-7 | Direction aggregation (`LONG`/`SHORT` separately, or `BOTH` as one-or-two claims) | changes the claim count and multiplicity | Claim / multiplicity |
| H-A2-8 | Cost basis confirmation (research modeled only) | keeps planes distinct | threshold |
| H-A2-9 | Minimum `n` for a directional claim | no adopted number exists | Claim verdict |
| H-A2-10 | Confidence level / CI method confirmation | 95% + normal approx is code-only | statistics |
| H-A2-11 | Robustness definition (object/input/statistic/pass condition/producer) | current artifact is not directional | Qualification criterion |
| H-A2-12 | Replication definition (same-dataset vs independent segment) | current artifact is same-dataset | Qualification criterion |
| H-A2-13 | Multiplicity family + declared correction method | method is OPEN; `m=1` breaks if two directions are two claims | Qualification criterion |
| H-A2-14 | Falsification condition | decides when FALSIFIED applies | Claim lifecycle |
| H-A2-15 | Minimal `QualificationResult` type/plane discriminator | prevents IC/directional confusion | Qualification contract |
| H-A2-16 | Whether to fix the `NOT_APPLICABLE` verifier drift | existing contract drift | Qualification contract |

---

## 20. STOP Conditions Encountered

Checked against the A2 HARD STOP list:

```text
STOP-1  change the A1 "independent claim type" decision ............ NOT TRIGGERED
STOP-2  reinterpret RESEARCH_OOS_EDGE as IC / ExecutionTruth / Sample NOT TRIGGERED
STOP-3  modify existing Claim governance semantics ................. NOT TRIGGERED
        (A2 proposes additive semantics only; it changes no existing rule)
STOP-4  add a new Human Gate ...................................... NOT TRIGGERED
STOP-5  add a new identity namespace .............................. NOT TRIGGERED
        (existing identity objects are sufficient; see §6)
STOP-6  change 22 bps / 17 bps / n>=50 / net>0 .................... NOT TRIGGERED
        (A2 explicitly refuses to reuse the 22 bps bar as a claim criterion)
STOP-7  change C06/C07/C08/D7/OMS/REAL_TRADING_ELIGIBLE/Certification NOT TRIGGERED
STOP-8  statistic not derivable from existing facts ................ NOT TRIGGERED
        (the measurement statistic is fully derivable; only the *claim
         proposition* choice is Human-owned, which is by design)
STOP-9  must change H03 canonical identity to finish A2 ............ NOT TRIGGERED
        (contract is H03-agnostic)
STOP-10 must adopt EVQ to define the Directional Claim ............. NOT TRIGGERED
STOP-11 requires synthetic data / synthetic evidence ............... NOT TRIGGERED
```

No STOP condition was hit. The open items are Human-owned semantics (§19),
which is the intended A2 output.

---

## 21. Decision Matrix

| 项目 | 当前事实 (FACT) | 建议 (PROPOSED) | Human Decision |
|---|---|---|---|
| Claim Type | IC-only in the Claim Plane; `RESEARCH_OOS_EDGE` is research evidence | additive `DIRECTIONAL_RETURN` claim type, independent of IC (A1=B) | materialize A1; approve the additive type |
| Proposition | none | `Run + H + direction D + horizon h → OOS direction-D forward returns carry <CRITERION>` | choose `<CRITERION>` |
| Statistic | `edge_bps = mean − cost`, `ci = edge ± 1.96·SE` (measurement) | reuse the measurement statistic as the claim statistic | confirm / reject |
| Sample Unit | `len(window_returns)`, one forward return per OOS point, `horizon_bars` | one direction-D forward-return observation over `h` bars | define independence of `n` |
| Overlap | not handled; i.i.d. assumed | none chosen | choose treatment (or accept unadjusted) |
| OOS Boundary | no partition; "OOS" is a run-scoped label | declared cutoff + purge ≥ horizon | choose |
| Direction | `±1` separate, trace-bound; `both` only worktree | one direction per claim | decide `BOTH` = one or two claims |
| Cost Basis | 17.0 research model; 22.0 certification; realized = EconomicSample | research modeled only | confirm |
| Minimum n | 10 (measurement), 50 (certification), 200×3 (IC claim) | none proposed | choose |
| CI | 95% normal approx, i.i.d., measurement metadata | keep as metadata unless the criterion needs it | decide role |
| Robustness | `regime-sliced-edge-v1`, LONG-only, existence+sha256 only | none | define |
| Replication | `cycle-agreement-v1`, same dataset | none | define |
| Multiplicity | `m=1` Holms vacuous; method OPEN | declare the family and method | choose |
| Lifecycle | CLAIMED / NOT_CLAIMED / INSUFFICIENT / FALSIFIED | insufficient→INSUFFICIENT, not-met→NOT_CLAIMED, falsified→FALSIFIED | confirm + falsification condition |
| Identity | run id + EvidenceIdentityV1 + trace ids + verdict fingerprint | reuse; no new namespace | confirm |
| Qualification Mapping | status + verdict fingerprint + 4 criteria; **no type discriminator** | add one immutable type/plane reference | approve the contract change |

---

## 22. Implementation Boundary

```text
THIS TASK DID NOT:
  modify ClaimSubmission / ClaimVerdict / QualificationResult
  add a DirectionalClaim class or DirectionalClaimId
  add a producer, adapter, validator, or test
  change any threshold, governance rule, or Frozen Zone path
  commit or push

THIS TASK DID:
  read the code, governance and prior slice reports
  write this one design document
  reconcile Master Context navigation (see §23)
```

The implementation entry criteria are: **A2 APPROVED** by a Human, with §19
resolved, followed by `CONTRACT → IMPLEMENT → VERIFY → COMMIT` for the smallest
authorized slice. Until then: `DO NOT IMPLEMENT`.

---

## 23. Master Context Reconciliation

Project-level facts that changed with the A1 = B decision: the *scope* of the
Directional Claim blocker is resolved; the *contract* is not. Master Context
navigation was updated accordingly, marked as pending materialization, recording
the frontier as `Directional Claim semantic contract — HUMAN REVIEW REQUIRED`
with `Next Authorized Action = HUMAN DECISION`. The Master Context was not used
to approve anything, and the A2 proposal is not recorded as adopted semantics.

---

## 24. Final Recommendation

1. Treat A1 = B as the working scope, and **materialize** it (decision artifact +
   Change Ledger row) before any implementation.
2. Approve (or amend) the proposed contract shape in §5, and resolve §19 in the
   order: proposition → statistic → sample unit → overlap → OOS → direction →
   cost → minimum n → CI → robustness → replication → multiplicity → lifecycle →
   Qualification discriminator.
3. Do **not** reuse the Certification 22 bps bar, the `AlphaEvidence.certified`
   flag, the EVQ criterion mappings, or the same-dataset replication artifact as
   directional claim semantics.
4. Keep H03 and EVQ isolated: H03 only after its own identity decision; EVQ only
   if separately adopted.
5. Implementation remains blocked until A2 approval.

```text
A2 STATUS = READY FOR HUMAN DECISION
```
