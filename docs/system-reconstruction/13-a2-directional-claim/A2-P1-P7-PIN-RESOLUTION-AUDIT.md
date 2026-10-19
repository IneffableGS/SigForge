# A2 — P1–P7 Pin Resolution Audit (READ-ONLY)

> **Type:** read-only ownership audit. No implementation, no contract change, no
> commit.
> **Baseline:** `master` @ `06692c9`, 2026-09-30. Frozen Zone ZERO-DIFF.
> **Question answered:** for each of P1–P7, *which existing canonical owner
> already owns this semantic?* — then classify `A` canonical reuse / `B` contract
> materialization / `C` Human decision required / `D` STOP.
> **Not reopened:** Q1–Q8, Robustness, Replication, Multiplicity, Falsification —
> except where a pin turned out to contradict the recommendation (see P3, §5.3).

---

## 1. Baseline

| Item | Verified |
|---|---|
| HEAD | `06692c9fe7cb8f5f732873f2a1a41782af363b8c` |
| Branch | `master` |
| Frozen Zone | **ZERO-DIFF** |
| Tracked WIP | 12 files (pre-existing, user-owned, untouched) |
| A2 artifacts | `A2-DIRECTIONAL-CLAIM-APPROVAL.md`, `…-CONTRACT.md` (tracked at `06692c9`); `…-CONTRACT-DRAFT.md`, `…-Q1-Q8-CALIBRATION.md` (untracked drafts) |
| Existing pin audit | none (this is the first) |

---

## 2. Scope

Resolve P1 block size · P2 bootstrap R/seed · P3 percentile construction ·
P4 falsification band · P5 multiplicity p-value · P6 claim type ·
P7 direction resolution · plus the evaluation-contract carrier (§10).

Method: for each pin, locate the **canonical owner** in the priority order
*closed governance → canonical contract → canonical Claim Plane primitive →
canonical producer → canonical verifier → same-plane stable precedent*. Only when
no owner exists does the pin become Human-owned.

---

## 3. P1 — Block size

```text
P1 recommendation:   CANONICAL REUSE (A)
Recommended value:   block = max(1, int(sqrt(n)))
Canonical owner:     Claim Plane — claim_stats.circular_block_bootstrap_means
                     (specified by docs/implementation/EP1_Phase11_Implementation_Plan.md, I4/HG-3)
Evidence:            src/sigforge/layer7_evolution/alpha/claim_stats.py:46-75
                     docs/implementation/EP1_Phase11_Implementation_Plan.md:31, :146, :238
New semantics:       NO
Human decision:      NO
```

Answers to the required questions:

| # | Question | Answer |
|---|---|---|
| 1 | Which primitive belongs to the canonical Claim Plane? | `claim_stats.circular_block_bootstrap_means` (`alpha/claim_stats.py:46`) |
| 2 | Is its block-size rule already canonical semantics? | **Yes.** The module docstring states *"Bootstrap is a circular block bootstrap (block length = max(1, int(sqrt(n))), R = ClaimPolicy.bootstrap_r)"*, and the canonical implementation plan pins the same rule verbatim (`EP1_Phase11_Implementation_Plan.md:146`: `ci_lower（circular block bootstrap：block length = max(1, int(sqrt(n)))，R=5000，window_seed 派生 RNG）`) |
| 3 | Is `wave2b` the Claim Plane or a research/experimental precedent? | Research plane. `research/wave2b.py` belongs to the Wave-2 research program; its consumers are `wave2c`, `wave2d`, `scripts/h_xsec_*`, `scripts/oi_unit_discovery.py`. **No Claim Plane consumer.** |
| 4 | Does `h_xsec` have governance authority? | **No.** `CHG-2026-09-016` item (9): *"h_xsec script reclassified research-only (AUTHORITY=NONE)"* |
| 5 | Should the Directional Claim inherit `sqrt(n)`? | **Yes** — the Directional Claim enters the *existing Claim Plane* (A1/A2), so it inherits that plane's own statistic |
| 6 | Does horizon-as-block-size introduce a new statistical assumption? | **Yes.** It asserts the dependence horizon equals the prediction horizon — a different modelling claim from √n and not owned by any existing contract for this plane |
| 7 | Would choosing horizon need new governance approval? | **Yes** (it would be a new statistical semantics for the claim plane) |
| 8 | Is choosing √n just reuse? | **Yes** |

> No artificial either/or is manufactured: the √n owner is the plane the claim
> lives in. `h_xsec`'s `block_size = 24` (== its horizon) is a research-only
> precedent with `AUTHORITY=NONE`.

---

## 4. P2 — Bootstrap R and seed

```text
P2 recommendation:   CANONICAL REUSE (A)
Recommended value:   R = ClaimPolicy.bootstrap_r = 5000
                     seed = derive_window_seed(base_seed, window_index),
                            base_seed from the claim submission (ClaimSubmission.seed, default 0)
Canonical owner:     ClaimPolicy (frozen thresholds, claim_policy_v1)
                     + claim_stats.derive_window_seed (HG-3 per-window seed stream)
Evidence:            src/sigforge/layer7_evolution/alpha/claim_policy.py:22-25
                     src/sigforge/layer7_evolution/alpha/claim_stats.py:36-39, :76-90
                     docs/implementation/EP1_Phase11_Implementation_Plan.md:79, :238
New semantics:       NO
Human decision:      NO
```

| # | Question | Answer |
|---|---|---|
| 1 | Owner of `bootstrap_r = 5000`? | `ClaimPolicy` (`claim_policy.py:25`), version `claim_policy_v1`; the module states *"Any threshold change requires an ADR"* |
| 2 | Canonical Claim Plane? | **Yes** — `ClaimPolicy` is the frozen claim-plane threshold object; `test_defaults_frozen` pins `ci_level=0.95 / ci_lower_bound_min=0.0 / bootstrap_r=5000 / version="claim_policy_v1"` (`EP1_Phase11_Implementation_Plan.md:79`) |
| 3 | Is a seed already contracted? | **Yes, structurally:** `derive_window_seed(base_seed, window_index) = base_seed ^ (0x9E3779B97F4A7C15 * (window_index+1))`, and the base seed is the claim submission's `seed` field (`ClaimSubmission.seed: int = 0`) |
| 4 | Deterministic convention? | Yes: per-window independent seed stream (HG-3), plan line 238 *"固定 seed 流"*; `np.random.default_rng(seed)` is reproducible |
| 5 | Inherit 5000? | **Yes** |
| 6 | Is 2000 only another research precedent? | **Yes** — `wave2b`/`h_xsec` `n_boot=2000, seed=0` is the research plane |
| 7 | Is a new governance semantic required? | **No** |
| 8 | `same input + same contract → same result`? | **Yes**, given the base seed is carried by the contract/submission and the RNG derivation is fixed |

---

## 5. P3 — Percentile construction  ⚠ includes a factual conflict

```text
P3 recommendation:   CANONICAL REUSE (A) — reuse claim_stats._bootstrap_ci verbatim
Canonical owner:     Claim Plane — claim_stats._bootstrap_ci
Exact percentile rule:
                     alpha = 1 - ci_level
                     lower = quantile(means, alpha)        # ci_level 0.95 -> q(0.05)
                     upper = quantile(means, 1 - alpha)    # ci_level 0.95 -> q(0.95)
Evidence:            src/sigforge/layer7_evolution/alpha/claim_stats.py:76-90
                     docs/implementation/EP1_Phase11_Implementation_Plan.md:31 ("单侧 95% CI"), :135
New semantics:       NO (if reused verbatim)
Human decision:      NO to reuse; YES if the Human wants a different construction
```

| # | Question | Answer |
|---|---|---|
| 1 | Is `_bootstrap_ci` the canonical Claim Plane primitive? | **Yes** (`window_claim_stats` → `_bootstrap_ci`) |
| 2 | Is "percentile bootstrap CI" contracted? | Effectively yes: the plan specifies a *per-cycle single-sided block-bootstrap 95% CI* and the code implements it; ADR-0514 itself contains **no** bootstrap/quantile text, so the operative owner is `ClaimPolicy` + `claim_stats` + the EP1 Phase 11 plan |
| 3 | At 95%, is it `q(0.025)` / `q(0.975)`? | **NO — this is the conflict.** The code sets `alpha = 1 - ci_level` (= 0.05) and uses `q(alpha)` / `q(1-alpha)` ⇒ **q(0.05) / q(0.95)**. `q(0.025)/q(0.975)` would require `alpha = (1 - ci_level)/2`, which is **not** what the canonical code does. The plan line 31 calls it **单侧 (single-sided) 95% CI**, consistent with the 5% lower tail |
| 4 | Any other Claim Plane percentile convention? | None found |
| 5 | Does EVQ carry authority? | **No** (governance adoption unresolved) |

**Conflict report (per the "report, do not self-modify" rule).** The A2 draft and
the Q1–Q8 calibration describe the rule as *"two-sided `quantile(α), quantile(1−α)`"*,
which is correct as written, but if it is read as the customary
`q(0.025)/q(0.975)` it contradicts the code. **Because Q1 makes `ci_low > 0` a
criterion, this tail choice changes verdicts.** Adopting a two-sided
`q(0.025)/q(0.975)` construction would **change an existing canonical statistic**
⇒ new semantics ⇒ Human decision. Recommendation: reuse the code exactly
(`lower = q(1 − ci_level)` = q(0.05) at 95%).

Do **not** introduce BCa, studentized bootstrap, one-sided variants beyond the
existing rule, Newey-West or HAC.

---

## 6. P4 — Falsification noise band

```text
P4 recommendation:   DEFER (C — HUMAN DECISION REQUIRED) for the band;
                     the ci_upper < 0 half alone is reusable (A)
Canonical owner:     claim_stats.decide_falsified (IC units only)
Evidence:            src/sigforge/layer7_evolution/alpha/claim_stats.py:141-152
                     src/sigforge/layer7_evolution/alpha/claim_verdict.py:98 (default (-0.02, 0.02))
                     HEAD:src/sigforge/layer7_evolution/alpha/hypothesis_registry.py (H03: (-0.015, 0.015))
New semantics:       YES (any bps-valued band would be new)
Human decision:      YES
```

Search result: the only falsification-band artefact in the repository is
`falsifiable_ic_range`, expressed in **IC units** (per-hypothesis registry values;
`(-0.02, 0.02)` as the `evaluate_claim` default). **No bps-valued falsification
band exists** in contracts, governance, research, claim, qualification or
evaluation artifacts.

Structure of the existing semantics:

```text
decide_falsified = (ci_upper < 0.0)  OR  (lo <= normalized_mean <= hi)
                    ^ unit-agnostic       ^ requires the band parameter
```

⇒ The first half can be reused as-is for bps returns; the second half **cannot be
instantiated** without a Human-supplied band. Explicitly forbidden: `band = 0`,
copying the IC band, and using 22 bps / 17 bps as a band.

---

## 7. P5 — Multiplicity p-value source

```text
P5 recommendation:   HUMAN DECISION REQUIRED (C) — see §16 revision.
                     Reusing one_sided_p_value is available but is a semantic
                     acceptance, not a canonical fact: no governance text
                     authorises an i.i.d. normal p-value inside a
                     block-bootstrap verdict family, and it has no
                     production/Claim-Plane consumer.
Canonical owner:     application/multiplicity_governance.py (RG-05 infra; Holm per RG-06 Human Gate 2026-09-17)
Evidence:            src/sigforge/application/multiplicity_governance.py:125-129, :167-186
                     consumers: scripts/research/rg05_*.py, scripts/research/rg06_execute.py, tests/test_holm.py
New semantics:       NO (to reuse); YES if a dependence-consistent p-value is required
Human decision:      NO to reuse as-is; YES only to replace it
```

| # | Question | Answer |
|---|---|---|
| 1 | Owner of `one_sided_p_value`? | `application/multiplicity_governance.py` (RG-06 section: *"Holm step-down multiple testing correction (RG-06, Human Gate 2026-09-17)"*) |
| 2 | Canonical consumers? | **Only research scripts** (`rg05_v2_research/execute`, `rg06_execute`) and `tests/test_holm.py`. No `src/` consumer uses it |
| 3 | Does it assume i.i.d.? | **Yes, explicitly**: *"Uses the normal approximation (consistent with the 1.96 × SE CI used throughout the certification pipeline)"* |
| 4 | Does a block-bootstrap p-value primitive exist? | **No** — repository-wide search for `bootstrap_p` / bootstrap p-value constructs returns nothing |
| 5 | Is defining one new statistical semantics? | **Yes** (a bootstrap p-value is not in the repository) |
| 6 | Is Holm itself closed? | **Yes** — RG-06 Human Gate 2026-09-17; `holm_step_down(p_values, alpha=0.05)` is the implementation |
| 7 | Is the multiplicity family confirmed? | Confirmed as *"the research unit's declared attempt enumeration"*; the family **boundary** (does LONG+SHORT enter one family?) is still a Human item |
| 8 | Must a new p-value construction be Human-decided? | **Yes** |

**Caveat (recorded, not a blocker for reuse).** Its own docstring frames the value
as an *ordering device*: *"For the purpose of Holm ordering, only the relative
magnitude matters."* Reusing it is therefore canonical reuse — but it mixes an
i.i.d. normal assumption into a verdict family whose CI (Q4) is block-bootstrap.
If the Human requires the p-value to share Q4's dependence treatment, that is new
statistical semantics and becomes a `C` / Human decision. Per instruction, the
bootstrap p-value is **not** auto-derived from `Q4 = block bootstrap`.

---

## 8. P6 — Claim type

```text
P6 recommendation:   CONTRACT MATERIALIZATION (B) — implementation-eligible only after contract approval
Canonical owner:     layer7_evolution/alpha/claim_evidence.ClaimSubmission.claim_type
Evidence:            src/sigforge/layer7_evolution/alpha/claim_evidence.py:36, :63
New semantics:       NO (A1 already approved the type's existence)
Human decision:      NO beyond the pending contract approval
```

| # | Question | Answer |
|---|---|---|
| 1 | Did A1 approve the existence of a Directional Return Claim type? | **Yes** (`HG-A1-DIRECTIONAL-CLAIM-2026-09-30`, scope item 2) |
| 2 | Is adding `DIRECTIONAL_RETURN` mere materialization? | **Yes** — but it requires (a) extending the accepted vocabulary `VALID_CLAIM_TYPES = {per_regime, all, cross_regime, falsified}` (`claim_evidence.py:36`) and (b) the loader/verdict handling that value. Both are code changes, permitted **only after** contract approval |
| 3 | New identity namespace? | **No** — `claim_type` is a value inside the existing submission ⇒ verdict payload ⇒ existing fingerprint |
| 4 | New Human Gate? | **No** |
| 5 | Does it change `QualificationResult` identity? | **No** — the qualification payload is unchanged; only future *verdict* fingerprints differ for directional claims |
| 6 | Does it change existing IC claim semantics? | **No** — additive |

---

## 9. P7 — Direction resolution

```text
P7 recommendation:   B — CONTRACT MATERIALIZATION, adopting option A
Recommended value:   ClaimSubmission.direction  (explicit, ±1)
Canonical owner:     direction is already produced explicitly by the measurement
                     (canonical_research_measurement.build_directional_evidence)
Evidence:            src/sigforge/application/canonical_research_measurement.py:260-339
                       trace payload incl. direction: :299-307
                       returned record carries "direction": :316
                     src/sigforge/contracts/evidence_identity.py:22-40 (horizon but no direction field)
New semantics:       NO
Human decision:      NO (beyond contract approval)
```

Option comparison:

| Option | Feasible? | Verdict |
|---|---|---|
| **A — `ClaimSubmission.direction`** | Yes | **Recommended.** Explicit, deterministic, verifiable, non-inferential |
| B — parse the trace fingerprint | **No** | The "trace fingerprint" is a one-way `sha256` (`fingerprint({...})`); the direction cannot be recovered from it, and no canonical resolver/index exists. Opaque reverse decoding is explicitly forbidden |
| C — infer from `ResearchRun` / `StrategyDefinition` | Yes but inferential | Rejected: the identity objects carry `hypothesis_identity`, `economic_unit_version`, `horizon` — **no** direction; inference is forbidden by the stated principle |

Required confirmations:

| # | Question | Answer |
|---|---|---|
| 1 | Natural Claim-semantics field or a new identity? | Claim-semantics field on the existing submission contract; **not** an identity |
| 2 | Does it change `QualificationResult` identity? | **No** — it changes the submission ⇒ future verdict payload/fingerprint only |
| 3 | Can `submission.direction == evidence direction` be verified? | **Yes** — the measurement record already carries `"direction"` (±1) next to `window_returns`, `sample_n`, `horizon`, `_evidence_trace_id`; the verifier can compare the explicit values |
| 4 | New `DirectionalClaimId`? | **No** |
| 5 | New governance decision? | **No** (materialization under A1/A2) |

---

## 10. Evaluation Contract Carrier

```text
Carrier = existing per-run run_root/evaluation_contract.json   (SAFE)
```

| # | Question | Answer |
|---|---|---|
| 1 | Is the artifact from a canonical producer? | It is written by HEAD-tracked application orchestration `research_foundation_run._evaluation_contract_ref` (`research_foundation_run.py:173-182`, kind `vs02b-run-evaluation-contract-v1`). **Caveat:** its only in-repo callers are tests (`test_vs02b_real_research_foundation`, `test_slice_b_admission`, `test_md_claim_qualification`, `test_me_certification_path`); the claim adapter uses a **different** ref convention (`claim_plane_adapter.py:254` passes `_sha256_text("vs02b-run-evaluation-contract")`, a label hash, not the artifact hash). Both are 64-hex, so both satisfy the field validator. **The contract must pin which convention is canonical** — recommend the artifact-hash convention because it is verifiable |
| 2 | Is `evaluation_contract_ref` identity-bearing? | **Yes** — it is a key of `QualificationResult.canonical_payload()` (`contracts/qualification_result.py`) |
| 3 | Would adding `claim_plane` / `evaluation_cutoff` / `evaluation_window` / `purge_bars` affect only future runs? | **Yes** — the artifact is per-run; its sha256 is that run's ref |
| 4 | Any historical object identity change? | **No** — historical `evaluation_contract.json` files and their refs are untouched; existing `QualificationResult` fingerprints recompute identically |
| 5 | Does it change `ReplayManifest` authority? | **No** (no field touched; L1 remains the replay authority) |
| 6 | Does it change `DatasetIdentity`? | **No** (and `dataset_window` stays metadata-only) |
| 7 | New EvaluationContract identity namespace? | **No** — one artifact, one hash, no new namespace, no `DirectionalEvaluationContractId` |
| 8 | Would a verifier reject unknown fields? | **No** — there is no schema validator on the artifact; the only operations are `_write_json` + `_sha256_file` (and one test asserting presence) |
| 9 | Is the only consequence a future-run contract-ref change? | **Yes** |

⇒ Carrier confirmed: `evaluation_contract.json`, **extended**, not replaced.

---

## 11. Canonical Owner Matrix

| Semantic | Canonical owner | Existing? | Reuse? | New semantics? | Human decision? |
|---|---|---:|---:|---:|---:|
| block size | `alpha/claim_stats.circular_block_bootstrap_means` (+ EP1 Phase 11 I4 plan) | YES | YES — `max(1, int(sqrt(n)))` | NO | **NO** |
| bootstrap R | `ClaimPolicy.bootstrap_r` (`claim_policy.py:25`) | YES | YES — `5000` | NO | **NO** |
| seed | `claim_stats.derive_window_seed` + `ClaimSubmission.seed` | YES | YES — per-window stream, base = submission seed (default 0) | NO | **NO** |
| percentile CI | `claim_stats._bootstrap_ci` (`:76-90`) | YES | YES — `q(1−ci_level)` / `q(ci_level)`; **NOTE: q(0.05)/q(0.95) at 95%, not q(0.025)/q(0.975)** | NO (verbatim) / YES (if changed) | **NO to reuse; YES to change** |
| falsification band | `claim_stats.decide_falsified` (IC units only) | band: **NO** | `ci_upper < 0` half: YES; band: **cannot** | YES (any bps band) | **YES** |
| p-value | `application/multiplicity_governance.one_sided_p_value` (RG-06) | YES (i.i.d. normal) | YES as the Holm ordering device | NO (reuse) / YES (if dependence-consistent) | **NO to reuse; YES to replace** |
| claim type | `claim_evidence.ClaimSubmission.claim_type` (+ A1 decision) | YES | B — extend vocabulary | NO | **NO** (beyond contract approval) |
| direction | measurement record + submission field | YES (measurement side) | B — add the explicit submission field | NO | **NO** (beyond contract approval) |
| evaluation boundary | `research_foundation_run` → `evaluation_contract.json` | YES (pattern + artifact + hash-ref) | B — extend the artifact | NO | **NO** (pin the ref convention) |

---

## 12. Human Decision Required

```text
C-class (no canonical owner; choosing = creating new semantics)
  P4  Directional falsification noise band (bps) — or an explicit decision to
      drop the band and keep only `ci_upper < 0`

Conditional C (only if the Human rejects canonical reuse)
  P3  adopt a two-sided q(0.025)/q(0.975) construction instead of the canonical
      single-sided q(0.05)/q(0.95)  → changes an existing statistic
  P5  require a dependence-consistent (bootstrap) p-value instead of the
      canonical i.i.d. ordering device

Already-open items from earlier phases (unchanged, not reopened here)
  Q7  minimum n for a directional claim
  Robustness criterion definition
  Replication criterion definition
  Multiplicity family boundary (LONG + SHORT in one family?)
  Contract approval itself (the DRAFT is not approved)
```

Everything else in P1–P7 is **Codex-determinable from existing canonical
semantics**.

---

## 13. Implementation Readiness

```text
IMPLEMENTATION READY = NO
```

Reason: P4 has no canonical owner (a bps falsification band would be new
semantics), and Q7 / Robustness / Replication / the multiplicity family boundary
remain Human-owned. P1, P2, P3(as-reused), P6, P7 and the evaluation-contract
carrier are resolved as reuse/materialization and require **no** new governance.

---

## 14. Boundary

```text
source changes      ZERO
test changes        ZERO
contract changes    ZERO
governance changes  ZERO
Frozen Zone         ZERO-DIFF
commit              NONE
push                NONE
new identity        NONE
new Human Gate      NONE
threshold change    NONE
new statistical method  NONE
```

The only artifact produced is this audit report. No capability gap was found that
would require a code change to answer a pin.

---

## 15. Final Recommendation

```text
P1 = A  CANONICAL REUSE   block = max(1, int(sqrt(n)))
P2 = A  CANONICAL REUSE   R = 5000; per-window derived seed, base = submission seed
P3 = A  CANONICAL REUSE   lower = q(1 - ci_level)  [q(0.05) at 95%], upper = q(ci_level)
                          ⚠ conflict reported: the draft's q(0.025)/q(0.975) reading
                            is NOT the canonical rule
P4 = C  HUMAN DECISION    no bps falsification band exists; ci_upper < 0 half reusable
P5 = A  CANONICAL REUSE   one_sided_p_value as the Holm ordering device, caveat recorded
P6 = B  MATERIALIZATION   DIRECTIONAL_RETURN claim type (additive, no new identity)
P7 = B  MATERIALIZATION   ClaimSubmission.direction (option A; option B is infeasible)
```

```text
Evaluation Contract Carrier = existing run_root/evaluation_contract.json (extend;
                              pin the ref convention: artifact sha256, not a label hash)

Human Decisions Still Required = P4 band · Q7 minimum n · Robustness ·
                                 Replication · Multiplicity family boundary ·
                                 contract approval (P3/P5 only if reuse is rejected)

Implementation Ready = NO
```

---

## 16. Final Semantic Re-Check (P4 · P5 · Q7 · R1 · R2 · M1)

Re-checked at the same baseline `06692c9`. This section **revises** the P5
classification above and records the Q7 fact correction. It does not reopen
Q1–Q6/Q8.

| Item | Previous | Re-check | Evidence | Final Status |
|---|---|---|---|---|
| **P4** | HUMAN DECISION REQUIRED | No canonical bps noise band; `ci_upper < 0` is the reusable IC semantics; 17 bps = `CONSERVATIVE_MODEL`, 22 bps = Certification | `alpha/claim_stats.decide_falsified`; `alpha/claim_verdict.py:98`; `config/governance.yaml` (`production_min_edge_bps: 22.0`); `alpha/production_contract.py` | **HUMAN DECISION REQUIRED** |
| **P5** | CANONICAL REUSE (A) | **Revised → C.** Holm itself is closed (RG-06), but the *p-value construction* for a claim-plane verdict is not contracted; the only device is an i.i.d. normal approximation with **no** production/Claim-Plane consumer and **no** canonical bootstrap p-value anywhere | `application/multiplicity_governance.py:125-129, :167-186` (consumers: `scripts/research/rg05_*`, `rg06_execute`, `tests/test_holm.py` only); repo-wide search for a bootstrap p-value = 0 hits | **HUMAN DECISION REQUIRED** |
| **Q7** | DEFER | Still no basis, but the `n≥10` wording is **corrected**: it is a code default, and governance lists `min_samples=10` as an *open documentation gap*. `n≥50` = Certification (`config/governance.yaml certification_min_samples: 50`); `n≥200 × 3` = IC Claim (`2026-09-research-qualification-and-planes.md`, roadmap, RUAC v1, KNOWN-AMBIGUITIES) | `docs/governance/2026-09-16-certification-authority-consolidation.md` §12 item 16 ("`min_samples=10` governance documentation gap"); `alpha/evidence_pipeline._edge_stats(min_samples=10)`; `alpha/evidence_validation.validate_alpha_evidence(min_samples=10)` | **OPEN / HUMAN DECISION REQUIRED** (no adopted basis for any directional minimum) |
| **R1** | DEFERRED | Confirmed deferred: no canonical directional robustness producer or criterion definition; the only artifact is run-defined VS-02B `regime-sliced-edge-v1` (LONG-only, same dataset, 22 bps internal, hash-verified only); governance mentions robustness only in passing | `research_foundation_run.build_criterion_artifacts`; `docs/governance/2026-09-research-qualification-and-planes.md:58`; `docs/governance/2026-09-16-certification-authority-consolidation.md:95` | **DEFERRED** |
| **R2** | CONFIRMED (independent time segment) | Confirmed **deferred** for the claim plane: no contract defines "independent segment"; `cycle-agreement-v1` is same-dataset thirds; the genuine independent-replication precedent (`scripts/h_xsec_4h_replication.py`) is research-only with `AUTHORITY=NONE` | `research_foundation_run.build_criterion_artifacts` (`cycle-agreement-v1`); `scripts/h_xsec_4h_replication.py`; `CHG-2026-09-016` item 9 | **DEFERRED** (Human must define the independent-segment contract) |
| **M1** | HUMAN DECISION REQUIRED | Strengthened evidence: neither `ResearchAttempt` nor `DeclaredSearchSpace` carries a direction axis, duplicate attempt identities are rejected, and no canonical producer computes `tests_conducted` | `contracts/research_attempt.py:50-60`; `application/attempt_enumeration.py:38-51` (`families/assets/label_horizons/transformations/conditioning/cells` — no direction); `multiplicity_governance.evaluate_multiplicity`; `CHG-2026-09-018/019/020/023` | **HUMAN DECISION REQUIRED** |

### 16.1 Cross-check (C1–C6)

| Check | Result |
|---|---|
| C1 — Q7 vs Certification `n≥50` | **No pollution.** 50 belongs to Certification (`config/governance.yaml`, `research_certification.DEFAULT_MIN_SAMPLES`); B2/B3 keep the planes separate. The live risk is the reverse: copying 50 (or 200) into the directional claim |
| C2 — P4 vs 17/22 bps | **No misuse.** 17 bps is the research `CONSERVATIVE_MODEL`; 22 bps is the Certification `ci_low` bar. Neither is a noise band |
| C3 — P5: is "Holm closed" = "p-value construction closed"? | **No.** RG-06 closed the *correction procedure*; the p-value *construction* for a claim-plane verdict is unowned and unapproved for this use |
| C4 — R1 vs `regime-sliced-edge-v1` | **Not canonical.** Run-defined VS-02B artifact: LONG-only, same-dataset, 22 bps internal, existence+sha256 verification only |
| C5 — R2 vs same-dataset split | **Correctly refused.** Thirds of one dataset are not independent replication |
| C6 — M1: does LONG/SHORT require a new identity? | **No.** Direction is a Claim-level dimension; the open question is the family boundary and the fact that the attempt identity cannot currently express direction — neither implies a new identity namespace |

### 16.2 Re-check verdict

```text
P4 = HUMAN DECISION REQUIRED (C)
P5 = HUMAN DECISION REQUIRED (C)   [revised from A]
Q7 = OPEN / HUMAN DECISION REQUIRED (C)
R1 = DEFERRED
R2 = DEFERRED
M1 = HUMAN DECISION REQUIRED (C)

A2 Contract        = NOT APPROVED
Implementation Ready = NO
```

No STOP condition was triggered: A1 is uncontradicted by HEAD, A2 does not
conflict with any existing governance decision, no threshold/identity/authority
change is implied, and the Frozen Zone remains ZERO-DIFF.
