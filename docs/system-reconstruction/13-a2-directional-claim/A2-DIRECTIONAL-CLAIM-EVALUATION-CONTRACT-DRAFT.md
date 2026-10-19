# A2 — Directional Claim Evaluation Contract (DRAFT — PENDING HUMAN APPROVAL)

> **SUPERSEDED (2026-09-30):** the decisions this draft awaited have been made
> (`P4-A`, `P5-A`, `Q7-B`, `M1-A`; `R1`/`R2` deferred) and the contract is now
> **materialized** in `A2-DIRECTIONAL-CLAIM-CONTRACT.md`. The blocking pins listed
> in §4 below are **resolved**; read that document, not this one, as the
> contract. This file is retained as the pre-materialization record only.
>
> **Status:** `DRAFT / NOT APPROVED`. Nothing in this document is adopted
> semantics, and nothing here authorises code, contract, threshold or identity
> changes.
> **Input:** the Human "Final Human Decision Recommendation" set
> (Q1–Q8 + Robustness / Replication / Multiplicity / Falsification), 2026-09-30.
> **Baseline:** `master` @ `06692c9`, 2026-09-30. Frozen Zone ZERO-DIFF.
> **Prior state:** A1 = B materialized (`HG-A1-DIRECTIONAL-CLAIM-2026-09-30`,
> `CHG-2026-09-070`); A2 approved at governance/boundary level only; calibration
> `PASS`; `IMPLEMENTATION READY = NO`.
> **Role of this document:** execute the *Contract Materialization* step of the
> recommendation (§17) **as a draft**. Approval is the Human's; Codex does not
> approve, invent or change semantics.

---

## 1. Verification of the Recommendation Set

Each recommended item was re-checked against current HEAD. Verdict vocabulary:
`CONFIRMED` = holds as written · `CONFIRMED-WITH-PIN` = holds, but a parameter
must be explicitly pinned before implementation · `REFINE` = the intent holds
but the stated mechanism needs adjustment.

| Item | Recommendation | Verdict | Evidence / pin required |
|---|---|---|---|
| Q1 | `edge_bps > 0 AND ci_low_bps > 0`, threshold 0 | `CONFIRMED` | `ClaimPolicy.ci_lower_bound_min = 0.0` + `evaluate_window` already AND-gates `stats.ci_lower > ci_lower_bound_min`; no new threshold introduced |
| Q2 | `sample_n` = raw valid observations; no `effective_n` | `CONFIRMED` | both evidence builders use `len(window_returns)`; `alpha/dataset.py` already separates raw / usable / independent |
| Q3 | declared cutoff + window + boundary purge ≥ horizon, via evaluation contract + minimal adapter | `CONFIRMED-WITH-PIN` | no RUN/Replay cutoff exists; the natural home is the existing per-run `evaluation_contract.json` (see §3.3). Pin: cutoff/window/purge field names and units |
| Q4 | block bootstrap over raw overlapping observations, reusing the existing primitive | `CONFIRMED-WITH-PIN` | `claim_stats.circular_block_bootstrap_means` exists at HEAD; **but** block-size rule has two conflicting precedents (§4 P1), and R differs (§4 P2) |
| Q5 | one direction = one claim; `BOTH` = two claims | `CONFIRMED` | `build_directional_evidence(±1)` binds direction into the trace fingerprint; `ResearchAttempt` has no direction axis (consistent with direction being a Claim-level dimension) |
| Q6 | discriminator required, bound through existing `evaluation_contract_ref`; no new `QualificationResult` field | `CONFIRMED` | `result_id == SHA256(canonical_payload)`; payload enumerates keys; `evaluation_contract_ref` is already required and already identity-bearing |
| Q7 | `DEFER` minimum n | `CONFIRMED` | 10 = measurement floor, 50 = Certification, 200×3 = IC Claim; no directional basis |
| Q8 | 95% CI, method follows Q4 | `CONFIRMED-WITH-PIN` | `ClaimPolicy.ci_level = 0.95`; percentile construction must be pinned (§4 P3) |
| Robustness | `DEFER`; reject existing artifact | `CONFIRMED` | `regime-sliced-edge-v1` is LONG-only, same-dataset, 22 bps-internal, hash-verified only |
| Replication | independent time segment | `CONFIRMED` | `scripts/h_xsec_4h_replication.py` is the engineering precedent; `cycle-agreement-v1` thirds are same-dataset |
| Multiplicity | declared attempt family + Holm step-down | `CONFIRMED-WITH-PIN` | `holm_step_down` exists; family boundary = declared attempt enumeration; pin the p-value source (§4 P5) |
| Falsification | reuse existing `ci_upper < 0` / noise-band | `CONFIRMED-WITH-PIN` | `decide_falsified` exists in IC units; the **band value in bps** must be pinned (§4 P4) |
| `AlphaEvidence.certified` | forbidden as claim input | `CONFIRMED` | `= ci_low >= 22.0`; consumed only by Candidate/EvidencePackage/Certification; leak check into claim/qualification = clean |
| Cost | research modeled cost only (17 bps, CONSERVATIVE_MODEL) | `CONFIRMED` | `PRODUCTION_CONSERVATIVE_TCA_BPS`; STOP-7 closed the semantics; no realized-cost path |

**Overall: the recommendation set is consistent with project evidence.** No item
was rejected. Seven items carry a required parameter pin (§4) before
implementation can begin.

---

## 2. Recommended Bundle (as submitted — still PENDING)

```text
Q1 = edge_bps > 0 AND ci_low_bps > 0          (threshold 0)
Q2 = sample_n = raw valid directional forward-return observations
Q3 = declared evaluation cutoff + window + boundary purge >= horizon
     (evaluation contract + minimal adapter; no RUN/Replay identity change)
Q4 = block bootstrap over raw overlapping observations (reuse existing primitive)
Q5 = one direction = one claim (BOTH = two claims)
Q6 = discriminator via existing evaluation_contract_ref (no new field)
Q7 = DEFER minimum n
Q8 = 95% CI, method follows Q4
Robustness   = DEFER (define directional robustness later; do not reuse regime-sliced-edge-v1)
Replication  = independent time segment
Multiplicity = declared research-attempt family + Holm step-down
Falsification = existing ci_upper / noise-band semantics
```

---

## 3. Contract Materialization (the 14 required items)

Each item is pinned to its **existing** source. `REUSE` = take the existing
symbol/contract unchanged · `EXTEND` = add fields inside an existing artifact
(no new identity) · `PIN` = a value the Human must state.

### 3.1 Identity & plane

| # | Item | Value | Mechanism | Source |
|---|---|---|---|---|
| 1 | `claim_plane` | `DIRECTIONAL_RETURN` (vs `IC`) | `EXTEND` — carried by `evaluation_contract_ref`; **no** new `QualificationResult` field, **no** new identity namespace, **no** `DirectionalClaimId` | `contracts/qualification_result.py` (`canonical_payload()` enumerates keys ⇒ new field = fingerprint change) |
| 2 | Direction ↔ evidence binding | direction is a Claim-level dimension | `REUSE` — direction is already bound inside the validation trace id produced by `build_directional_evidence` | `application/canonical_research_measurement.py:299-307` |
| 3 | Claim submission carrier | directional claim type | `PIN` — `ClaimSubmission.claim_type` is currently validated against `{per_regime, all, cross_regime, falsified}`; a directional value requires an additive contract change **after** approval | `layer7_evolution/alpha/claim_evidence.py:36-60` |
| 4 | Provenance | run / evidence identity | `REUSE` — `ResearchRun.research_run_id`, `EvidenceIdentityV1` (`evidence_type = RESEARCH_OOS_EDGE`, `horizon`, `sample_n`, `validation_trace_ids`) | `contracts/evidence_identity.py` |

### 3.2 Statistics

| # | Item | Value | Mechanism | Source |
|---|---|---|---|---|
| 5 | Criterion | `edge_bps > 0 AND ci_low_bps > 0` | `REUSE` the shape of the IC gate (threshold 0) | `alpha/claim_policy.py` (`ci_lower_bound_min = 0.0`), `alpha/claim_stats.evaluate_window` |
| 6 | Statistic | `edge_bps = mean(returns_bps) − cost_bps` (research cost basis) | `REUSE` — measured statistic already exists and is what the evidence carries | `alpha/evidence_pipeline._edge_stats`; `AlphaEvidence.net_edge_bps` / `gross_edge_bps` |
| 7 | `sample_n` semantics | raw valid directional forward-return observations; **not** an independent count | `REUSE` | `AlphaEvidence.sample_count`; `EvidenceIdentityV1.sample_n` |
| 8 | Cost basis | research `CONSERVATIVE_MODEL` (17 bps) — never realized | `REUSE` | `alpha/production_contract.PRODUCTION_CONSERVATIVE_TCA_BPS`; `CHG-2026-09-068` (STOP-7) |
| 9 | CI level | 95% | `REUSE` | `ClaimPolicy.ci_level = 0.95` |
| 10 | Dependence treatment | block bootstrap over the raw series | `REUSE` primitive; `PIN` block-size rule, repetitions, seed, percentile construction (§4 P1–P3) | `alpha/claim_stats.circular_block_bootstrap_means`, `_bootstrap_ci` |

### 3.3 Evaluation boundary (Q3)

| # | Item | Value | Mechanism |
|---|---|---|---|
| 11 | Declared evaluation boundary | `evaluation_cutoff` + `evaluation_window` + `purge_bars ≥ horizon_bars` | `EXTEND` the existing per-run `evaluation_contract.json`. That artifact already exists, already carries `rules {min_samples, cost_bps, cert_bar_bps, horizon_bars}`, is already frozen with `frozen_at_utc`, and its **sha256 is already the `evaluation_contract_ref`** consumed by `build_qualification_result`. Adding boundary fields changes only **future** runs' refs, so no historical `QualificationResult` fingerprint is invalidated. |

Constraints (from the decision set, all `FACT`-compatible):

```text
do NOT modify ReplayManifest identity
do NOT create a new dataset identity
do NOT promote DatasetIdentity.dataset_window to identity
   (it is metadata-only by contract)
the boundary defines the Claim population and prevents boundary contamination;
it is NOT required to remove overlap INSIDE the population (that is Q4)
```

Existing implementations the adapter may reuse (all at HEAD):
`research/wave2a._window_bounds` (`oos_frac 0.6`, `purge = horizon`,
`embargo = max(horizon, 1% n)`), `layer2_forecast/training/purged_cv`
(`purge_gap`, `embargo_pct`), `alpha/dataset.*capacity*` (non-overlapping
independent series + `purge_bars`), and the RG-05 approved convention
(`purge = horizon`, `embargo 0.02`, `step 6`, `min_train 60`; `CHG-2026-09-019`).

### 3.4 Lifecycle & criteria

| # | Item | Value | Mechanism | Source |
|---|---|---|---|---|
| 12 | Lifecycle | reuse `CLAIMED / NOT_CLAIMED / INSUFFICIENT / FALSIFIED`; insufficient → `INSUFFICIENT`, criterion not met → `NOT_CLAIMED`, falsified → `FALSIFIED` | `REUSE` | `alpha/claim_verdict.py` |
| 13 | Falsification | `ci_upper < 0` plus the noise-band condition | `REUSE` semantics; `PIN` the band value in bps (§4 P4) | `alpha/claim_stats.decide_falsified` |
| 14 | Multiplicity | family = the declared research-attempt enumeration; correction = Holm step-down | `REUSE` | `application/multiplicity_governance.holm_step_down`, `evaluate_multiplicity`; `contracts/research_attempt.py`; `CHG-2026-09-018/019/020/023` |
| 15 | Qualification mapping | `claim_status` + `claim_verdict_fingerprint` + 4 criteria + lock → `QUALIFIED` | `REUSE` unchanged | `application/qualification_result_producer.py` |

Robustness and Replication criteria stay `DEFER` / `to be defined`: with them
unset, `build_qualification_result` yields `NOT_RUN` for those criteria, so
`QUALIFIED` is unreachable **by design** until they are defined. That is the
correct fail-closed behaviour, not a defect.

---

## 4. Blocking Pins (must be resolved before implementation)

These are not new semantics — they are parameters the decision set explicitly
requires the contract to pin, and where **existing code contains two or more
different precedents**.

| Pin | Question | Existing precedent A | Existing precedent B | Why it blocks |
|---|---|---|---|---|
| **P1** | Block-size rule | `claim_stats.circular_block_bootstrap_means`: block = `max(1, ⌊√n⌋)` — **not** tied to horizon | `wave2b.time_block_bootstrap_mean_ci`: caller passes `block_size`; `h_xsec_4h_*` passed **24 = horizon** | With overlapping forward windows of `horizon_bars`, √n and horizon are different modelling claims; "reuse existing parameters" is ambiguous |
| **P2** | Repetitions & seed | `ClaimPolicy.bootstrap_r = 5000` (claim plane) | `wave2b`/`h_xsec`: `n_boot = 2000`, `seed = 0` | Reproducibility and identity depend on it |
| **P3** | Percentile construction | `_bootstrap_ci`: two-sided, `lower = quantile(α)`, `upper = quantile(1−α)` where `α = 1 − ci_level` | EVQ used "two-sided 95%" from the same core (non-canonical) | `ci_low > 0` is a criterion, so the tail convention is a governed semantic |
| **P4** | Falsification noise band in bps | IC uses `falsifiable_ic_range` in IC units (e.g. H03 `(−0.015, 0.015)`) | — no bps-valued band exists in the repository | The band parameter is unset; an implicit "band = 0" would silently redefine falsification |
| **P5** | Multiplicity p-value source | `multiplicity_governance.one_sided_p_value(mean, std, n)` = **normal approximation (i.i.d.)** | `circular_block_bootstrap_means` can yield a bootstrap p-value (e.g. share of resampled means ≤ 0) without new statistics | Holm ordering would otherwise rest on an i.i.d. assumption that Q4 explicitly rejects |
| **P6** | Directional claim-type value | `VALID_CLAIM_TYPES = {per_regime, all, cross_regime, falsified}` | — | The validator rejects any new value; an additive value (or a distinct submission path) is a contract change |
| **P7** | Direction resolution | direction lives in the trace fingerprint, **not** in `EvidenceIdentityV1` (which has `horizon` but no direction field) | — | The claim must resolve direction deterministically (from the trace id, the submission, or the run) |

`P1`–`P7` are all resolvable **with existing primitives**; none requires a new
statistical method. Until they are pinned, `IMPLEMENTATION READY = NO`.

---

## 5. Forbidden (unchanged by this draft)

```text
22 bps · 50 · 200 × 3 · any new threshold        → not part of this contract
17 bps → realized execution cost                 → forbidden
ExecutionTruth / EconomicSample into Claim       → forbidden
AlphaEvidence.certified / evidence_gate_passed   → forbidden as claim input
Newey-West / HAC / effective-N / FDR / BH        → would be NEW statistics: STOP
new identity namespace / DirectionalClaimId      → forbidden
new QualificationResult identity field           → forbidden (fingerprint impact)
EVQ policy constants or criterion mappings       → not adopted: do not use
H03 as contract foundation                       → forbidden (example only)
ReplayManifest / DatasetIdentity identity change → forbidden
```

---

## 6. Approval Checklist (Human)

```text
[ ] Confirm Q1–Q8 + Robustness / Replication / Multiplicity / Falsification as submitted
[ ] Pin P1 block-size rule
[ ] Pin P2 repetitions + seed
[ ] Pin P3 percentile construction
[ ] Pin P4 falsification band (bps)
[ ] Pin P5 multiplicity p-value source
[ ] Pin P6 directional claim-type value (additive contract change)
[ ] Pin P7 direction resolution point
[ ] Confirm the evaluation-boundary carrier (extend evaluation_contract.json)
```

After the pins are recorded and the contract is approved, the sequence is:

```text
Contract approved
   ↓  (Human)
IMPLEMENTATION READY = YES
   ↓
minimal adapter + producer
   ↓
focused tests
   ↓
real research run
   ↓
Qualification
```

No code, test, contract, threshold, identity or Frozen Zone change was made by
this document. It is a draft awaiting approval.
