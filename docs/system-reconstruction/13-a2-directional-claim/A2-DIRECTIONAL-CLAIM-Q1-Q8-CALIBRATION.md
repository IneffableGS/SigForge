# A2 — Directional Return Claim: Q1–Q8 + Supplementary Calibration (READ-ONLY)

> **Type:** read-only, evidence-driven calibration audit. No implementation.
> **Baseline:** `master` @ `06692c9` (`docs(governance): materialize A1=B …`),
> 2026-09-30. Frozen Zone ZERO-DIFF. No source / test / governance / contract /
> config change. No commit, no push.
> **Purpose:** decide whether the proposed Q1–Q8 + 3 supplementary decisions are
> compatible with the project's real code, statistics, governance and planes —
> then **recommend**, **not** implement.
>
> **Verdict labels:** `CONFIRM` = the proposal holds against project evidence ·
> `CONFIRM-WITH-CHANGE` = the intent holds but the stated mechanism does not ·
> `REJECT` = project evidence contradicts it · `DEFER` = insufficient basis.

---

## 1. Executive Result

```text
A2 Calibration        = PASS (with 5 CONFIRM-WITH-CHANGE / 2 DEFER items)
Implementation Ready  = NO
```

Five headline findings that change the picture:

1. **`ci_low > 0` is already adopted claim-plane semantics** — `ClaimPolicy`
   (`ci_level = 0.95`, `ci_lower_bound_min = 0.0`) gates IC windows on
   `stats.ci_lower > 0` (`evaluate_window`). Q1's proposed criterion is a direct
   structural analogue of an **existing adopted** rule, not a new invention.
2. **Block bootstrap is NOT new statistical semantics.** Two implementations
   already exist at HEAD: `claim_stats.circular_block_bootstrap_means` (the IC
   claim plane's own resampling core, block = ⌊√n⌋, R = 5000) and
   `research/wave2b.time_block_bootstrap_mean_ci` (timestamp-block, R = 2000).
   There is **no** Newey-West / HAC / effective-n anywhere.
3. **Q3 has no canonical RUN-level support.** `ResearchRun` has **no** evaluation
   cutoff; `ReplayManifest` has **no** window semantics; `DatasetIdentity.dataset_window`
   is explicitly *metadata only, never identity-bearing*. The H03/VS-02B run has no
   train/OOS split and no purge/embargo — its "944 OOS points" are exactly
   `range(ma_slow=50, 1000 − horizon 6)` = 944 consecutive overlapping windows.
   The pattern **is** implementable (research-plane precedents exist) but only via
   an adapter plus a declared evaluation contract.
4. **The project already separates raw vs independent samples** —
   `alpha/dataset.py` reports `raw_samples`, `usable_samples` and
   `independent_samples` separately and builds the OOS split on the independent
   (non-overlapping) series with `purge_bars`. Q2's proposal matches existing code.
5. **Q6 has a hidden cost.** `QualificationResult.result_id ==
   SHA256(canonical_payload)`, and `canonical_payload()` enumerates its keys. Adding
   a new identity-bearing discriminator **changes every historical qualification
   fingerprint** (persisted artifacts exist under `data/foundation_runs/**` and
   `docs/audits/**`). The need is real; the mechanism should reuse an existing
   identity-bearing slot.

---

## 2. Baseline

| Item | Verified |
|---|---|
| HEAD | `06692c9fe7cb8f5f732873f2a1a41782af363b8c` |
| Branch | `master` |
| Worktree | 12 tracked modifications + large untracked surface (pre-existing user WIP; unchanged by this audit) |
| Frozen Zone | **ZERO-DIFF** |
| A2 artifacts present | `13-a2-directional-claim/A2-DIRECTIONAL-CLAIM-APPROVAL.md`, `…-CONTRACT.md` (both tracked at `06692c9`) |
| `12-vs02c/` | present (`VS-02C-claim-plane-qualification.md`) |
| This task's changes | one file (this report) |

No new Human Decision or governance artifact conflicting with the A2 scope was
found. `CHG-2026-09-070` (A1 = B materialization) is the only A2-era ledger row.

---

## 3. Whole Research-Path Trace (facts that bear on Q1–Q8)

| Layer | Canonical producer | Contract / identity | Validator / store | Consumer | Key fact for this audit |
|---|---|---|---|---|---|
| Dataset | `persist_dataset` / L1 builders | `DatasetIdentity` (`dataset_ref`, files, `lock_sha256`; `dataset_window` = **metadata only**) | `dataset_manifest.verify_dataset_identity` | ReplayManifest, ResearchRun | dataset window is **not** identity-bearing and carries no cutoff semantics |
| Replay | L1 replay builder | `ReplayManifest` (`replay_ref`, `dataset_ref`, byte/logical identity, provider/requirement refs) | L1 replay contract | ResearchRun | **no** cutoff / window fields at all |
| Run | `build_canonical_research_run` / `build_research_run` | `ResearchRun` (`run_kind`, `research_unit_ref`, `lock_sha256`, dataset/hypothesis identity, `economic_unit_version`, `sequence_ref`, admission refs) | `ResearchRunStore` (fail-closed, sequence recomputed) | Measurement | **no** evaluation cutoff, **no** evaluation window, **no** purge/embargo |
| Hypothesis | `HypothesisRegistry` | `HypothesisIdentity` (`mapping_fingerprint`) | registry store | Run, evidence identity | HEAD direction vocabulary = `{long, short, neutral}` |
| Measurement | `measure_admitted_run` → `measure_oos` / `measure_event_direction_oos` | `OosPoint(ts, raw_prob, label, forward_return, regime)` | `_require_finite` | evidence builders | one point **per bar** (bar-scan) ⇒ **overlapping** forward windows of `horizon_bars` |
| Evidence | `build_evidence` / `build_directional_evidence` | `AlphaEvidence` + `EvidenceIdentityV1` (`evidence_type = RESEARCH_OOS_EDGE`, `horizon`, `sample_n`, `validation_trace_ids`) | `validate_alpha_evidence` | criterion artifacts, adapter | direction is bound **inside the trace fingerprint**, not as an `AlphaEvidence` field |
| Criteria | `build_criterion_artifacts` | `criterion/{oos,robustness,replication,multiplicity}.json` | `build_qualification_result` (existence + sha256 only) | Qualification | methods are run-defined; **no** semantic inspection |
| Claim | `claim_plane_adapter` / CLI | `ClaimSubmission` (`claim_type ∈ {per_regime, all, cross_regime, falsified}`, `data_cutoff`, `window_end`, universe/panel/cycle refs) | `EvaluationLedger` (`alpha_validation`) | `evaluate_claim` | claim type today = IC **modality**, not a plane discriminator |
| Verdict | `evaluate_claim` | `ClaimVerdict` (`status`, windows, cycles, `provenance_fingerprint`) | `record_submission` / `write_report` | Qualification | verdict fingerprint = `sha256(canonical json)` |
| Qualification | `build_qualification_result` | `QualificationResult` (`claim_status`, `claim_verdict_fingerprint`, `evaluation_contract_ref`, 4 criteria, `evidence_refs`) | verifier + store | Candidate | **no** claim-type/plane field; `evaluation_contract_ref` is identity-bearing |
| Candidate → Certification | `form_candidate`, `evidence_package_producer`, `research_certification` | `Candidate`, `EvidencePackage`, `CertificationDecision` | decision store + provenance verifier | authority | Certification = `ci_low ≥ 22`, `n ≥ 50`, `net > 0`, **and** verified `DIRECTIONAL_TRADE_EDGE` |

---

## 4. Statistical Implementation Inventory (repository-wide)

| Primitive | Location | Parameters | Used by |
|---|---|---|---|
| Normal-approximation edge CI | `alpha/evidence_pipeline._edge_stats` | `edge = mean − cost`; `SE = stdev/√n`; `±1.96·SE`; `certified = ci_low ≥ min_edge_bps` | `compute_measured_edge`, `validate_alpha_evidence` (→ `AlphaEvidence`) |
| Circular block bootstrap | `alpha/claim_stats.circular_block_bootstrap_means` | block = `max(1, ⌊√n⌋)`; `R = ClaimPolicy.bootstrap_r = 5000`; per-window seed | `window_claim_stats` (IC claim plane, HG-3); reused by EVQ |
| Timestamp block bootstrap | `research/wave2b.time_block_bootstrap_mean_ci` | `block_size` (adaptive ≥2), `n_boot = 2000`, 2.5/97.5 percentiles | `wave2c`, `wave2d`, `scripts/h_xsec_4h_{discovery,robustness,replication}.py`, `scripts/oi_unit_discovery.py` |
| Purged walk-forward | `layer2_forecast/training/purged_cv.walkforward_oos_indices` | `min_train_samples`, `step`, `purge_gap`, `embargo_pct` | `trainer.py`, `alpha/evidence_pipeline.run_walkforward_oos` (purge_gap 26), `alpha/research_evaluation.py` |
| IS/OOS window bounds | `research/wave2a._window_bounds` (mirrored in `scripts/r4_momentum_research.py`) | `oos_frac 0.6`, `purge = horizon`, `embargo = max(horizon, 1% n)`, `min_bars 40` | wave2a/d, r4 momentum research |
| Non-overlapping sampling | `research/evaluator.evaluate_signal_array(sampling_interval=…)`; `alpha/dataset.*capacity*` (`samples.iloc[::n]`, `purge_bars`) | step = horizon | wave2a/b/d, r4, h_xsec scripts, model-based dataset capacity |
| Multiplicity correction | `application/multiplicity_governance.holm_step_down`, `one_sided_p_value` | Holm step-down, `alpha = 0.05` | RG-05 infrastructure; `build_qualification_result` via `multiplicity_governance` |
| **Absent** | Newey-West · HAC · effective-n · FDR/BH correction | — | **0 hits** across `src/ tests/ scripts/ tools/` |

---

## 5. Q1–Q8 Recommendation Matrix

| Decision | Current Proposal | Project Evidence | Recommendation | Confidence |
|---|---|---|---|---|
| **Q1** Criterion | `edge_bps > 0 AND ci_low_bps > 0` | `ClaimPolicy.ci_lower_bound_min = 0.0` + `evaluate_window` requires `stats.ci_lower > 0`, ANDed with positive mean-equivalent (`normalized_ic_mean > hi`); Certification independently uses `ci_low ≥ 22` + `net > 0` (different plane) | **CONFIRM** the shape (`edge > 0 AND ci_low > 0`), threshold = **0**, and explicitly **do not** port 22 bps / 50 / 200. Valid only together with Q8's CI method | **HIGH** (shape) |
| **Q2** Sample unit | `sample_n` = raw observation count; independence separate | `sample_n = len(window_returns)` in both evidence builders; `EvidenceIdentityV1.sample_n` mirrors it; `alpha/dataset.py` already distinguishes `raw_samples` / `usable_samples` / `independent_samples` | **CONFIRM** raw observation count as `sample_n`; keep independence in Q4; do **not** introduce `effective_n` | **HIGH** |
| **Q3** OOS boundary | declared cutoff + evaluation window + purge ≥ horizon | `ResearchRun`: **no** cutoff/window. `ReplayManifest`: **no** window. `DatasetIdentity.dataset_window`: metadata-only. H03/VS-02B: no split, no purge; 944 = `range(50, 1000−6)`. Precedents exist: `wave2a._window_bounds` (purge = horizon), `purged_cv`, `alpha/dataset.py` (purge_bars + non-overlap), RG-05 approved `purge=horizon / embargo .02 / step 6 / min_train 60`; `ClaimSubmission` already declares `data_cutoff` + `window_end` | **CONFIRM-WITH-CHANGE** — the *intent* is right and implementable, but there is **no canonical RUN-level support**: it needs an adapter **plus** a declared, recorded evaluation contract. Classification = **B (minimal adapter)**, not A. The choice of boundary is Human-owned. Recommend adopting the project's own precedent (purge ≥ horizon, embargo = max(horizon, 1% n)) rather than inventing | **MEDIUM-HIGH** |
| **Q4** Dependence / overlap | unresolved; candidate block bootstrap | Overlap is real and unhandled: bar-scan emits one point per bar with `horizon_bars` forward windows; event path can also overlap. `_edge_stats` implies i.i.d. (`stdev/√n`, 1.96). Two block-bootstrap primitives exist at HEAD; no Newey-West/HAC | **CONFIRM-WITH-CHANGE** — block bootstrap is **not** new semantics; reuse `circular_block_bootstrap_means`. The genuinely open choice is between two **already-precedented** options: (i) block-bootstrap CI over raw overlapping observations (claim plane), or (ii) non-overlapping sampling at `horizon` + normal CI (RG-05 approved convention). Human must pick; **inventing** a method (Newey-West/HAC/effective-n) = STOP | **MEDIUM** |
| **Q5** Direction | one direction = one claim; no `BOTH` | `build_directional_evidence(direction=±1)` binds direction into the trace fingerprint ⇒ LONG/SHORT already yield **distinct** `EvidenceIdentityV1`; HEAD claim vocabulary has no `both`; `direction_scope="both"` exists **at HEAD** but only in the research evaluator/scripts | **CONFIRM** one direction per claim; `BOTH` = two claims; two directions in one research effort ⇒ `m ≥ 2` (see Multiplicity) | **HIGH** |
| **Q6** Qualification discriminator | add `claim_type` / `claim_plane` | `ClaimSubmission.claim_type` today = IC modality (`per_regime/all/cross_regime/falsified`), not a plane tag. `QualificationResult` has **no** type field; `evaluation_contract_ref` + `evidence_refs` are identity-bearing. `result_id == SHA256(canonical_payload)` ⇒ a **new field changes every historical fingerprint** (persisted artifacts exist) | **CONFIRM-WITH-CHANGE** — a discriminator **is** needed (an IC `CLAIMED` and a DIRECTIONAL `CLAIMED` are currently indistinguishable), but prefer binding the claim type into the **existing** identity-bearing `evaluation_contract_ref` (or a typed claim reference inside `evidence_refs`) over adding a field that invalidates historical result ids. Mechanism = Human contract decision | **MEDIUM-HIGH** |
| **Q7** Minimum n | unresolved → DEFER | `10` = measurement floor (`_edge_stats` / `validate_alpha_evidence`); `50` = **Certification** (`DEFAULT_MIN_SAMPLES`); `200 × 3` = **IC claim** (`ClaimPolicy`, B2/B3, D-1). No directional basis exists | **CONFIRM DEFER** — no statistical or governance basis for a directional minimum; do not copy 50/200/22. Note the coupling: if Q3 adopts non-overlapping sampling, 944 raw points → ~157 (h = 6) or ~79 (h = 12), so an IC-derived `n ≥ 200` would be **unreachable** | **HIGH** |
| **Q8** CI | 95% + method | `ClaimPolicy.ci_level = 0.95` (adopted, ADR-0514); `wave2b` uses 2.5/97.5; measurement uses 1.96σ normal approx; RG-05 preregistration records "non-overlap sampling / **normal CI**"; claim plane uses circular block bootstrap | **CONFIRM-WITH-CHANGE** — 95% is canonical; the **method** must follow Q4. If Q1 uses `ci_low > 0`, the CI **stops being metadata and becomes governed semantics** (an adopted requirement). Recommend the claim-plane bootstrap if raw overlapping observations are kept | **MEDIUM** |

---

## 6. Supplementary Decision Matrix

| Decision | Recommendation | Evidence | Confidence |
|---|---|---|---|
| **Robustness** | **C — define directional robustness later** (do **not** reuse the existing artifact) | `build_criterion_artifacts` writes `robustness.json` as `regime-sliced-edge-v1` computed on the **LONG side only** (`p.raw_prob > 0.5`) with `_edge_stats(..., min_edge_bps = 22.0)` internally, on the **same dataset**; `build_qualification_result` verifies only existence + sha256, so "PASS" means "a file exists and hashes match". No directional object/input/statistic/pass-condition/producer exists. Option D (no robustness for the first claim) would conflict with `QUALIFICATION_CRITERIA` requiring 4 criteria for `QUALIFIED` unless separately decided | **HIGH** that A is wrong; C vs D is Human |
| **Replication** | **B — independent time segment** as the minimum genuinely-independent form (C = independent symbol/market as the stronger form); **reject A** | `replication.json` = `cycle-agreement-v1` over run-chronological **thirds of the same dataset** → not independent. A true independent-replication precedent exists in the project: `scripts/h_xsec_4h_replication.py` (own loader / own common grid / own ranking / own funding alignment, reusing only frozen canonical primitives; parameters frozen in pre-registration and first-round results used only for comparison) | **MEDIUM-HIGH** |
| **Multiplicity** | **family = the research unit's declared attempt enumeration; correction = Holm step-down** (existing canonical implementation) | `multiplicity_governance.evaluate_multiplicity`: `tests_conducted ≤ 1 → NOT_REQUIRED`; `> 1` without a declared method → **BLOCKED**; method OPEN by design. `holm_step_down` + `one_sided_p_value` exist at HEAD. RG-05 (`CHG-2026-09-018`) implemented the enumeration and `CHG-2026-09-020` / `CHG-2026-09-023` recorded the **approved** execution as "Holm / unit-wise / 36 cells". Attempt identity axes (`contracts/research_attempt.py`): asset × family × feature_set × parameterization × transformation × conditioning × label_horizon × dataset instance — **direction is not an explicit axis**, so LONG+SHORT would need either one family or two registered attempts | **HIGH** (method) / **MEDIUM** (family boundary) |

---

## 7. Additional Audits

### 7.1 Falsification

| Question | Answer |
|---|---|
| Existing FALSIFIED semantics? | **Yes.** `claim_stats.decide_falsified` = `ci_upper < 0.0` **OR** `lo ≤ normalized_mean ≤ hi` (the noise band) |
| FALSIFIED vs NOT_CLAIMED | `evaluate_claim`: all windows falsified → `FALSIFIED`; all windows pass → `CLAIMED` (needs lifecycle + submission); insufficient evidence → `INSUFFICIENT`; any other gate failure → `NOT_CLAIMED` |
| Symmetric criterion exists? | Yes — `ci_upper < 0` is the symmetric counterpart of `ci_lower > 0` |
| Proposed `edge < 0 AND ci_high < 0` | **CONFIRM-WITH-CHANGE**: the direction is right, but the adopted semantics uses a **single** condition (`ci_upper < 0`) **plus** a noise-band condition, not an AND of two conditions. Reuse the existing semantics (adapt the band) rather than inventing a stricter rule |

### 7.2 `AlphaEvidence.certified` (anti-drift)

```text
AlphaEvidence.certified = evidence_gate_passed
                        = _edge_stats(..., min_edge_bps = PRODUCTION_MIN_EDGE_BPS = 22.0)["certified"]
                        = (ci_low >= 22.0)
```

Consumers at HEAD: `application/certified_candidate.py`, `evidence_package_producer.py`,
`candidate_lifecycle.py`, `candidate_authorization_adapter.py`,
`strategy_authority.py`, `certification_provenance.py`, `trade_service.py`,
`cli/admin_alpha_commands.py` — i.e. the **Candidate / EvidencePackage /
Certification** chain.

**Leak check: PASS.** A targeted search for `certified` / `evidence_gate_passed`
across `claim_*.py` and `qualification_result*.py` returns **no matches**. The
Certification bar does not reach the Claim or Qualification plane today.

> Requirement for Directional Claim: it must **not** consume `certified` /
> `evidence_gate_passed` as a criterion — it is the Certification threshold living
> inside a research envelope.

### 7.3 17 bps

`production_contract.PRODUCTION_CONSERVATIVE_TCA_BPS = 17.0`; `PRODUCTION_MIN_EDGE_BPS = 22.0`.
`_edge_stats` subtracts the supplied `cost_bps` from the mean return, and
`validate_alpha_evidence(tca_bps=…)` defaults to 17.0; `research_foundation_run`
pins `cost_bps = 17.0` in its evaluation contract; `conservative_tca()` decomposes
to fee 10.0 + spread 1.5 + slippage 3.0 + funding + impact 0.5 + precision 0.5
(+ 5.0 statistical buffer for `min_edge_bps`).

`STOP-7` (`CHG-2026-09-068`) closed its semantics: 17.0 is a **research
`CONSERVATIVE_MODEL` assumption**, never realized execution cost; it must not be
promoted into `EconomicSample`. No cross-plane pollution found: `EconomicSample`
carries its own realized `fee` / `slippage` / `funding` / `net_bps`.

### 7.4 H03

No Research Unit Admission, no LOCK, no canonical unit identity at HEAD
(`H03-direct-no-unit`; ignored `h03-v1` / `h03-v1b` runs share one run id;
`no_unit_lock.json` explicitly forbids reading the carried hash as a LOCK).
⇒ The Directional Claim contract **must remain H03-agnostic**; H03 is an example /
test subject only.

### 7.5 EVQ

Code exists at HEAD; **governance adoption unresolved** (its
`HUMAN_DECISION_REF = "event-qualification-human-policy-decision-2026-09-29"` has no
artifact, ADR or ledger row; the same-dated design draft states its HD values are
UNSET). Its `min_n_per_direction = 50`, `min_net_bps = 0`, `aggregation = AND`,
criterion mappings (`oos ← Long`, `replication ← Short`, `robustness ← diagnostic
recorded`, `multiplicity ← both ran`) and `claim_status = "NOT_APPLICABLE"` output
must **not** be carried into the Directional Claim. EVQ does, however, prove that
`circular_block_bootstrap_means` is reusable outside the IC statistic — useful as
precedent for reuse, not as authority.

---

## 8. Final Recommended Bundle

```text
Q1 = CONFIRM B:  edge_bps > 0 AND ci_low_bps > 0   (threshold 0; never 22/50)
Q2 = CONFIRM:    sample_n = raw observation count; independence is a separate axis
Q3 = CONFIRM-WITH-CHANGE: declared cutoff + evaluation window + purge >= horizon,
                 implemented by a minimal research-plane adapter that REUSES
                 wave2a._window_bounds / purged_cv / alpha/dataset.py conventions,
                 and recorded in a declared evaluation contract
                 (no canonical RUN-level support exists today)
Q4 = CONFIRM-WITH-CHANGE: reuse an EXISTING block-bootstrap primitive; the open
                 choice is (i) block bootstrap over raw overlapping observations
                 [claim plane] vs (ii) non-overlapping sampling + normal CI
                 [RG-05 approved convention]. No new method may be invented.
Q5 = CONFIRM:    one direction = one claim; BOTH = two claims
Q6 = CONFIRM-WITH-CHANGE: discriminator required; bind it into the existing
                 identity-bearing evaluation_contract_ref (or evidence_refs)
                 instead of adding a field that invalidates historical result ids
Q7 = DEFER:      no basis for a directional minimum n; coupled to Q3 sampling
Q8 = CONFIRM-WITH-CHANGE: 95% is canonical; method must follow Q4; if Q1 uses
                 ci_low > 0 the CI becomes governed semantics, not metadata

Robustness   = C: define directional robustness later (existing artifact is
               LONG-only, same-dataset, existence+sha256 only)
Replication  = B: independent time segment (model it on scripts/h_xsec_4h_replication.py);
               reject same-dataset thirds as replication
Multiplicity = family = the unit's declared attempt enumeration;
               method = Holm step-down (existing canonical implementation)
```

---

## 9. Critical Conflicts

### 9.1 Where the audit agrees

| Item | Agreement |
|---|---|
| Q1 | `edge > 0 AND ci_low > 0` is consistent with adopted `ClaimPolicy` semantics; no new threshold needed |
| Q2 | raw observation count, independence separate — matches `alpha/dataset.py` |
| Q5 | one direction = one claim — matches the direction-bound trace fingerprint |
| Q7 | DEFER — no basis exists; copying 50/200/22 is forbidden |
| Replication | same-dataset thirds must not be called independent replication (confirmed) |
| Falsification | the symmetric direction (`ci_high < 0`) is already adopted |
| EVQ / H03 | both correctly treated as non-authoritative |

### 9.2 Where the audit conflicts or refines

| Item | Stated proposal | Conflict / refinement |
|---|---|---|
| **Q3** | "declared cutoff + evaluation window + purge ≥ horizon" as if supportable | Neither `ResearchRun` **nor** `ReplayManifest` carries a cutoff or window; `DatasetIdentity.dataset_window` is metadata-only. Classification is **B (adapter + declared evaluation contract)**, not "already canonical". Also: adopting `sampling_interval = horizon` **changes the sample unit** and therefore interacts with Q2/Q7 (944 → ~157 at h = 6) |
| **Q4** | block bootstrap may be a `NEW STATISTICAL SEMANTICS` requiring STOP | **Refuted**: two block-bootstrap primitives already exist at HEAD, one of them inside the claim plane. Nothing new needs to be invented; the only open item is choosing between two existing precedents |
| **Q7** | (defer) | Agreed, plus a concrete constraint: any non-overlapping Q3 sampling makes IC-derived `n ≥ 200` unreachable — the minimum must be sized against the realised sample unit |
| **Robustness** | options A/B/C/D | **A (reuse existing) is rejected** on evidence: LONG-only, same-dataset, 22 bps-internal, verified by hash only |
| **Replication** | options A/B/C/D | **A is rejected**; the project does have a genuine independent-replication pattern (`h_xsec_4h_replication.py`) to model on |
| **Multiplicity** | "family definition + correction method" | Method is already canonical (Holm step-down); the genuine open item is the **family boundary**, and `research_attempt` currently has **no direction axis**, so LONG+SHORT is not auto-counted as two attempts |
| **Q1** | B | Agreed in shape, but note the CI `ci_low` must then be **governed** (Q8), and the current `_edge_stats` CI is **normal-approximation/i.i.d.** — not the claim plane's bootstrap |
| **Q6** | add `claim_type` / `claim_plane` | The need is confirmed, but a **new identity-bearing field invalidates every historical `QualificationResult.result_id`**; prefer an existing identity-bearing slot |

---

## 10. Implementation Readiness

```text
IMPLEMENTATION READY = NO
```

Remaining Human-owned decisions (all statistical/semantic, none resolvable by
code inspection):

```text
1. Q1  final criterion wording (B confirmed in shape; the CI source must be fixed)
2. Q3  which OOS boundary is adopted, and its declaration location
       (whole window / declared cutoff / purged walk-forward)
3. Q4  which existing overlap treatment is adopted
       (block bootstrap over raw series  vs  non-overlapping sampling + normal CI)
4. Q5  formal adoption of one-direction-per-claim and of BOTH = two claims
5. Q6  the discriminator mechanism (existing slot vs new field) — contract decision
6. Q7  minimum n for a directional claim (no basis today)
7. Q8  CI method as governed semantics (follows Q4)
8. Robustness criterion definition (object / input / statistic / pass condition)
9. Replication criterion definition (independent segment vs symbol/market)
10. Multiplicity family boundary (does LONG+SHORT enter one family?)
11. Falsification condition for the directional contract
```

## 11. STOP Conditions Checked

```text
change A1                                  NOT TRIGGERED
change the A2 approved boundary            NOT TRIGGERED
change Certification                       NOT TRIGGERED
change 22 bps / n >= 50                    NOT TRIGGERED
change 17 bps semantics                    NOT TRIGGERED
new identity / new identity namespace      NOT TRIGGERED
new Human Gate                             NOT TRIGGERED
modify Frozen Zone                         NOT TRIGGERED
treat EVQ as canonical                     NOT TRIGGERED
treat H03 as contract foundation           NOT TRIGGERED
```

```text
A2 Calibration = PASS        (no HARD STOP triggered)
Implementation Ready = NO    (statistical semantics remain Human-owned)
```
