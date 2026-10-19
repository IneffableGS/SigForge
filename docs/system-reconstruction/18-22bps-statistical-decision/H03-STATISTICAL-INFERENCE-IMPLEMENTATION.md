# H03 — Statistical Inference Implementation (MBB)

> **Type:** implementation + verification of the LOCKED H03 statistical contract.
> No measurement, no CI consumer wiring, no Qualification, no Certification,
> no commit, no push, no orders.
> **Baseline:** `master` @ `35a784f`, 2026-09-30.
> Inputs (unchanged): `H03-STATISTICAL-CONTRACT-LOCK.md` and the locked artifacts
> under `data/foundation_runs/vs02b-h03/statistical_contract/`.

---

## 1. Result

```text
H03 Statistical Inference = PASS
```

```text
Locked Contract      VERIFIED   (stored fingerprint == recomputed fingerprint)
MBB                  PASS       (non-circular, L = 3 fixed, R = 5000)
Seed                 PASS       (P1 derive_event_seed, identity-derived)
Percentile CI        PASS       (2.5 / 97.5 of the bootstrap mean distribution)
Multiplicity         PASS       (m = 2 Holm-Bonferroni MECHANISM; see section 8)
Inference Artifact   PASS       (content-addressed, overwrite-protected)
Consumer Wiring      NOT DONE   (deliberately: would change Qualification /
                                 Certification semantics)
Real Measurement     NOT RUN
Qualification        NOT RUN
Certification        NOT RUN
Orders               ZERO
```

---

## 2. Baseline

```text
HEAD          35a784f919e12e124e17dbb15c7141bb11b0bd47
branch        master
working tree  12 pre-existing WIP tracked files (untouched) + the files added by
              this slice + the previous slice's untracked doc set
git diff --check -> exit 0
Frozen Zone   `git status` over src/sigforge/layer5_execution ·
              core/config/binance_env.py · core/secrets ·
              application/live_preflight.py · config/small_live · config/soak_demo
              -> EMPTY = ZERO-DIFF
no reset / clean / stash / checkout was run; no WIP was overwritten
```

---

## 3. Locked Contract Verification

```text
artifact   data/foundation_runs/vs02b-h03/statistical_contract/statistical_contract.json
stored     content_fingerprint = 366c93e4f94037a0c8b80fd005c554b3b0614b6602eb9ef6af87c3de2ea45e64
recomputed content_fingerprint = 366c93e4f94037a0c8b80fd005c554b3b0614b6602eb9ef6af87c3de2ea45e64
           -> MATCH  (STOP-01 / STOP-02 not triggered; the contract was NOT modified)
declaration data/foundation_runs/vs02b-h03/statistical_contract/multiplicity_declaration.json
stored     content_fingerprint = 0737a7655dce290957fa716401d3a95e3d1983d3f67d59ea473a970cb0a5e916
           m = 2 · method = HOLM_BONFERRONI · supersedes the historical m = 1 artifact
```

| Field | Value read from the locked contract |
|---|---|
| `contract_kind` / `contract_version` | `h03-statistical-contract-v1` / `1` |
| `research_run_id` | `50ce0726…` |
| `research_unit_ref` / `hypothesis_ref` | `H03-direct-no-unit` / `H03` |
| `dataset_ref` | `binance-spot-btcusdt-1h-1787000400000-1790596800000` |
| `evidence_ref` | `32396bbb32ba01ca9529b7c35f0b8097fa57de71f825a23138befa978c38c3c5` |
| `observation_semantics` / `observation_unit` | `EVENT` / `EVENT_OPPORTUNITY` |
| `horizon_bars` / `overlap_policy` | `9` / `ALLOW` |
| `economic_opportunity_semantics` | `UNDEFINED` |
| `inference_family` | `MOVING_BLOCK_BOOTSTRAP` |
| `block_length` / `block_length_rule` | `3` / `FIXED_PREDECLARED` |
| `bootstrap_R` | `5000` |
| `seed_discipline` | `IDENTITY_DERIVED_DERIVE_EVENT_SEED` |
| `small_sample_correction` | `NONE` |
| `tail_convention` / `tail_alpha` | `CENTRAL_95_TWO_SIDED_LOWER_ENDPOINT` / `0.05` |
| `lower_tail` / `upper_tail` / `ci_construction` | `0.025` / `0.975` / `PERCENTILE` |
| `multiplicity_*` | `CLAIM_PLANE` / `2` / `HOLM_BONFERRONI` |
| thresholds (referenced) | `22` bps · `50` samples · `17` bps cost · `0` net floor |

---

## 4. Existing Implementation Audit

Answers to the required audit questions (each verified in the repository, not
inferred from file names):

| # | Question | Finding |
|---|---|---|
| 1 | Does an MBB implementation already exist? | **NO** — a search for `moving_block` / `MBB` across `src/` and `tests/` returns only the contract's own enum string |
| 2 | Is there a bootstrap primitive that can be safely reused? | **partially** — `claim_stats.circular_block_bootstrap_means` (RNG pattern + per-replicate mean) and `np.random.default_rng(seed)` are reusable *patterns*; the sampler itself is not reusable (question 3) |
| 3 | How does the existing circular bootstrap differ? | **three ways**: it is **circular** (wraps `% n`, forbidden by MOVING_BLOCK_BOOTSTRAP), its block length is `max(1, floor(sqrt(n)))` (not a fixed pre-declared 3), and it is owned by the Claim Plane's own semantics. It is therefore NOT used as the H03 method |
| 4 | Is there an existing percentile helper? | no dedicated helper; the repository convention is numpy percentile/quantile (`wave2a`/`wave2b`/`wave2c`/`research/evaluator` use `np.percentile(means, 2.5/97.5)`; `event_qualification_statistics` uses `np.quantile(means, alpha/2)`) — reused as the same convention |
| 5 | Who canonically owns `derive_event_seed`? | `src/sigforge/application/event_qualification_statistics.py:47` (EVQ-2), used by `application/event_qualification_producer.py` |
| 6 | Can seed derivation be reused directly? | **yes** — reusing the exact P1 function with H03 identity material is what this slice does; its semantics were not modified |
| 7 | Is there an existing Claim-Plane bootstrap that could be misused? | **yes** — `claim_stats._bootstrap_ci` / `circular_block_bootstrap_means`; it is NOT consumed by this slice (no import edge) |
| 8 | What may be reused, what must be new? | reused: `derive_event_seed` (P1), `holm_step_down` (pure), `canonical_serialization.fingerprint`, the `default_rng` convention, the numpy-percentile convention, the `statistical_contract` loader. New: the non-circular moving-block sampler, the inference artifact schema, the inference producer/validator |
| 9 | Does the codebase already contain a different CI semantics? | **yes, two** — the normal-approximation `edge ± 1.96·se` (`evidence_pipeline._edge_stats`, `research_evaluation`, `research_pipeline`) and the percentile construction (`claim_stats`, `event_qualification_statistics`). The contract resolves this for H03: **PERCENTILE**. Neither existing site was changed |

```text
STOP-15 NOT triggered: the Claim-Plane bootstrap is a different family under a
different governance, and no reuse of its primitives was required — the H03
sampler was implemented minimally instead of adapting Claim semantics.
```

---

## 5. MBB Implementation

```text
file       src/sigforge/application/h03_statistical_inference.py
functions  moving_block_resample_indices()   one replicate's index array
           moving_block_bootstrap_means()    R replicate means
```

```text
algorithm (exactly the locked contract):
    block_length L = 3                <- read from the contract
    start positions 0 .. n - L        <- contiguous blocks only, NO wrap-around
    per replicate: draw ceil(n / L) starts with replacement
                   concatenate the L-length blocks in draw order
                   truncate to exactly n            (len(sample) == n)
                   compute the replicate mean over NET values
    R = 5000                          <- read from the contract
```

```text
Facts asserted by tests:
  T3  every drawn chunk is a contiguous run of exactly L (or the truncated tail),
      every start <= n - L, so the end of the series can never join its beginning
  T4  each replicate sample length is exactly n (no padding, no interpolation,
      no dropped remainder)
  no sqrt(n) rule, no adaptive rule, no data-dependent block length exists in the
  implementation (the only block length used is the contract's)
```

---

## 6. Seed Implementation

```text
file       src/sigforge/application/h03_statistical_inference.py
functions  seed_material()      builds "name=value" parts in the contract's order
           derive_h03_seed()    calls P1 derive_event_seed(*parts) -> (int, material)
owner      application/event_qualification_statistics.derive_event_seed
           (sha256 of the canonical JSON of the parts, first 16 hex -> int)
```

```text
seed material (contract seed_material_definition, unchanged order):
  bootstrap_R · cost_model · dataset_ref · evidence_ref · hypothesis_ref ·
  observation_unit · research_run_id · research_unit_ref

verified:
  same contract material  -> same seed      (T5: identical seed, identical means
                                             fingerprint, identical CI)
  changed identity part   -> changed seed   (T6: evidence_ref change, and a
                                             bootstrap_R change, both move the seed)
  recorded in the artifact: `seed` and `seed_material_reference` (the exact parts
  that were hashed), so the derivation is auditable rather than asserted
```

```text
FACT worth recording: the locked seed material has NO direction axis, so LONG and
SHORT instances of the same run derive the SAME seed (observed for the real
artifacts: 7742499883139096555 for both). This is a consequence of the LOCKED
contract, not a defect introduced here. Changing it would require amending the
contract (a new contract version) — see Remaining blocker #2.
```

---

## 7. Percentile Construction

```text
construction   ci_construction = PERCENTILE          (from the contract)
quantiles      lower = 0.025 · upper = 0.975         (from the contract)
implementation np.quantile(means, q)                 (numpy default 'linear'
                                                     interpolation — the same
                                                     convention as the existing
                                                     wave2a/2b/2c, research
                                                     evaluator and EVQ modules)
interval       ci_low  = percentile(bootstrap_means, 0.025)
               ci_high = percentile(bootstrap_means, 0.975)
```

```text
C1 semantics preserved: two-sided central 95%, LOWER endpoint, effective
alpha = 2.5%. No normal approximation, no t, no BCa, no studentised variant is
present in the module (T17/T18 and the source-scan test enforce the correction
boundary).

The CI is expressed in NET space: the contract's cost_bps is applied exactly once
to the GROSS input before resampling, and the artifact records
cost_applied_count = 1 plus cost_note ("17 bps is a research CONSERVATIVE_MODEL
assumption, not realized execution cost"). T13 proves single application:
constant GROSS = 17 bps -> NET = 0 -> CI = [0, 0]; constant GROSS = 34 -> NET = 17
(a double deduction would have produced 0).
```

---

## 8. Multiplicity

```text
contract declaration : CLAIM_PLANE · m = 2 · HOLM_BONFERRONI  (m = 2 already re-declared)
implementation       holm_rejections()                -> reuses the existing pure
                                                        primitive
                                                        multiplicity_governance.holm_step_down
                       build_multiplicity_calculation() -> records m, method, alpha,
                                                        thresholds, p-values, rejections
file                 src/sigforge/application/h03_statistical_inference.py
```

```text
Holm step-down over m = 2 with alpha = 0.05:
    sorted ascending; reject rank 1 if p(1) <= alpha/2 = 0.025;
    then reject rank 2 if p(2) <= alpha/1 = 0.05; stop at the first non-rejection.
    recorded thresholds: ["0.025", "0.05"] · m = 1 is REJECTED (T18).

BOUNDARY (explicit): the record is a multiplicity CALCULATION artifact with
`is_certification_verdict = false`. It does not consume or replace the C1
percentile interval, and it does not touch the Claim Plane's, Qualification's or
Certification's existing consumption semantics. `holm_step_down` was NOT modified.
```

```text
NOT produced in this slice: a real (non-fixture) multiplicity calculation record.
The locked contract declares the multiplicity METHOD but does not define a p-value
basis for H03, and this slice may not invent a statistic. The mechanism is
implemented and tested with explicit p-values; the p-value basis is a Human
decision (Remaining blocker #4).
```

---

## 9. Artifact Contract

```text
directory  data/foundation_runs/vs02b-h03/statistical_contract/inference/
files      long.json   content_fingerprint 899559de9633150eef28822ddd6fe906c086a34c9052dc97a78e53f9e83b4800
           short.json  content_fingerprint 232c1ab951bd73ac723c711b046f2fce0f72829fe894340db104b4bf2cd982d8
(non-identity artifacts: the fingerprint is CONTENT, not identity. No
 InferenceId / StatisticalInferenceId / H03InferenceId is created anywhere.)
```

| Field group | Fields |
|---|---|
| binding | `contract_fingerprint` · `research_run_id` · `research_unit_ref` · `hypothesis_ref` · `dataset_ref` · `evidence_ref` |
| observation | `direction` · `n` · `observation_semantics` · `observation_unit` · `horizon_bars` · `overlap_policy` |
| cost | `returns_basis` (GROSS_DIRECTION_ADJUSTED_BPS) · `returns_provenance` · `cost_model` · `cost_bps` · `cost_applied_count` (1) · `cost_note` |
| statistics | `mean_observed` (gross) · `net_mean_observed` · `ci_low` · `ci_high` · `statistic_precision_bps` (0.000001) |
| inference identity | `inference_family` · `block_length` · `block_length_rule` · `bootstrap_R` · `seed` · `seed_discipline` · `seed_material_definition` · `seed_material_reference` · `bootstrap_means_fingerprint` |
| tail | `ci_construction` · `tail_alpha` · `lower_quantile` · `upper_quantile` |
| correction | `small_sample_correction` (NONE) · `small_sample_limitation` (true) · `small_sample_note` |
| provenance | `producer` · `created_at_utc` · `content_fingerprint` |

```text
Real H03 artifacts (computed from the frozen 26 EVENT observations):
  long    n = 13 · gross mean 118.120425 · net mean 101.120425 · CI [28.904499, 180.966279]
  short   n = 13 · gross mean  17.518500 · net mean   0.518500 · CI [-27.453489, 37.760280]
  both    bootstrap_R = 5000 · block_length = 3 · cost_applied_count = 1

NO comparison against the 22 bps hurdle was performed in this slice, and none is
implied. The values above are recorded as inference outputs only.
```

```text
Input provenance for those artifacts: the 26 usable EVENT observations were
re-derived deterministically from the frozen run dataset with the committed code
path (detect_crossover_events(fast=20, slow=50); entry = signal bar + 1 close;
exit = entry + 9 close; fail-closed tail drop) and cross-checked against the
frozen audit artifact `audit-h03-h9-dependency-map.json`, matching it EXACTLY
(max |difference| = 0.0). No measurement-plane run, Claim, Qualification or
Certification was executed.

Persistence order (implemented): validate -> canonical serialize -> fingerprint ->
persist -> reload -> verify. Overwrite protection: same content -> IDEMPOTENT;
different content -> WRITE_CONFLICT (file untouched). Disk tampering is caught on
reload by the fingerprint check.
```

---

## 10. Tests

```text
Focused:     rtk pytest tests/test_h03_statistical_inference.py -q          = 37 passed
Contract:    rtk pytest tests/test_statistical_contract.py
                        tests/test_event_qualification_policy.py
                        tests/test_h03_statistical_inference.py -q        = 102 passed
Governance:  rtk pytest tests/governance -q                               = 137 passed
Full pytest: NOT RUN (allowed by this slice)
```

| Requirement | Test |
|---|---|
| T1 contract binding accepted | `test_t1_valid_locked_contract_is_accepted` |
| T2 changed / stale contract rejected | `test_t2_stale_fingerprint_contract_is_rejected`, `test_t2_changed_contract_content_is_rejected` |
| T3 contiguous blocks, no circular wrap | `test_t3_blocks_are_contiguous_and_never_wrap` |
| T4 replicate sample length == n | `test_t4_replicate_sample_length_equals_n` |
| T5 determinism | `test_t5_same_inputs_same_seed_distribution_and_ci` |
| T6 seed binding | `test_t6_changed_identity_material_changes_seed` |
| T7 block length L = 4 rejected | `test_t7_to_t10_parameter_deviation_is_rejected[block_length-4]` |
| T8 R = 4999 / 5001 rejected | same parametrisation (`bootstrap_R`) |
| T9 wrong tail rejected | same parametrisation (`lower_tail` / `upper_tail`) |
| T10 t / BCa / studentized rejected | same parametrisation (`small_sample_correction`) |
| T11 direction separation | `test_t11_directions_are_computed_separately_never_pooled` |
| T12 invalid returns rejected | `test_t12_invalid_returns_are_rejected`, `…too_few_observations…` |
| T13 single cost application | `test_t13_cost_is_applied_exactly_once` |
| T14 field change changes fingerprint | `test_t14_changing_one_field_changes_the_fingerprint` |
| T15 overwrite protection | `test_t15_overwrite_protection` |
| T16 disk tamper rejected on reload | `test_t16_disk_tamper_is_rejected_on_reload` |
| T17 Holm m = 2 | `test_t17_holm_m2_step_down` |
| T18 m = 1 rejected | `test_t18_m1_is_rejected` |
| T19 no consumer wiring | `test_t19_no_consumer_wiring_and_no_legacy_dependency`, `test_t19_producer_writes_only_the_inference_artifact` |
| T20 legacy isolation | `test_t19_no_consumer_wiring_and_no_legacy_dependency` (source scan) |
| §33 golden test | `test_golden_values_are_stable`, `test_golden_bootstrap_distribution_fingerprint_is_reproducible` |
| §34 statistical sanity | `test_sanity_constant_series_collapses_to_a_point_interval`, `…constant_positive_returns_are_finite`, `…n13_is_legal_but_flagged_as_small_sample` |
| real locked artifact (opt-in) | `test_real_locked_contract_artifact_if_present` (skips when the run artifact is absent) |

```text
Golden values (recorded from the first canonical computation, never hand-guessed;
fixture = 13 fixed synthetic returns with a fixed contract and fixed timestamp):
    seed                        = 7742499883139096555
    net_mean_observed           = -11.923077
    ci_low                      = -17.442308
    ci_high                     = -6.249519
    bootstrap_means_fingerprint = 80b067d969d74e157f5ac840fe99c08398f2f05ec706926973a904692832a5ee
```

---

## 11. Boundary

```text
22 bps                = UNCHANGED     17 bps   = UNCHANGED
n >= 50               = UNCHANGED     net > 0  = UNCHANGED
HD-1 / HD-2 / HD-3 / HD-4 / HD-5 / HD-6 / HD-7 = UNCHANGED (read, not re-decided)
Locked contract       = UNMODIFIED (fingerprint re-verified)
Multiplicity declaration = UNMODIFIED (m = 2 unchanged)
historical artifacts  = UNCHANGED (criterion/multiplicity.json m = 1 intact;
                        directional drift artifacts untouched)
Qualification / Certification / Candidate / Authority semantics = UNCHANGED
EvidencePackage semantics / Claim Plane = UNCHANGED
C06 / C07 / C08 / D7 / OMS / ExecutionTruth / EconomicSample = UNCHANGED
REAL_TRADING_ELIGIBLE = UNCHANGED
Frozen Zone           = ZERO-DIFF
Identity              = NONE created (no namespace, no id, no Human Gate)
Orders                = ZERO (real / demo / testnet / mainnet)
Binance API           = NOT CONTACTED
Real measurement      = NOT RUN
Qualification         = NOT RUN
Certification         = NOT RUN
Commit                = NOT DONE (forbidden in this slice)
Push                  = NOT DONE
```

```text
Files added by this slice (working tree, uncommitted):
    src/sigforge/application/h03_statistical_inference.py
    tests/test_h03_statistical_inference.py
    docs/system-reconstruction/18-22bps-statistical-decision/H03-STATISTICAL-INFERENCE-IMPLEMENTATION.md
Files written under the (gitignored) run root:
    data/foundation_runs/vs02b-h03/statistical_contract/inference/{long,short}.json
No pre-existing file was modified by this slice.
```

---

## 12. Remaining Blocker

```text
1. CONSUMER WIRING = NOT DONE (by design).
   Nothing reads the inference artifacts yet. Wiring them into measurement /
   Qualification / Certification would change those semantics (a STOP condition
   of this slice). The artifacts are designed to be referenced through existing
   ref fields (`evaluation_contract_ref` and peers) in a later slice.

2. THE SEED MATERIAL HAS NO DIRECTION AXIS.
   Consequence: LONG and SHORT derive the same seed (7742499883139096555) for the
   same run. This follows from the locked `seed_material_definition` and was not
   changed. If direction-separated seeds are wanted, the contract must be amended
   (new contract version) — a Human decision, not an implementation choice.

3. THE CONTRACT DOES NOT DECLARE entry/exit SEMANTICS.
   The observation construction (entry = signal bar + 1 close; exit = entry + 9
   close; fail-closed tail drop) is recorded in the artifact's
   `returns_provenance` rather than in the contract. Extending the contract to
   carry it is a new contract version — a Human decision.

4. THE p-VALUE BASIS FOR HOLM IS NOT DEFINED BY THE CONTRACT.
   The m = 2 Holm-Bonferroni mechanism is implemented and tested with explicit
   p-values, but no real multiplicity record was produced, because no p-value
   derivation is declared and this slice may not invent one.

5. CHANGE LEDGER ENTRY STILL DEFERRED (carried from the previous slice).
   `docs/governance/CHANGE-LEDGER.md` still carries unrelated uncommitted WIP; the
   prepared row for the contract lock lives in `H03-STATISTICAL-CONTRACT-LOCK.md`
   §11. This slice adds no ledger row (commit is forbidden here anyway).

6. THE ARTIFACT FINGERPRINT BINDS CONTENT, NOT STATISTICAL CORRECTNESS.
   A tamper that also recomputes the fingerprint is not detectable from the file
   alone; independent re-verification requires re-running with the same inputs and
   comparing `bootstrap_means_fingerprint` (which is bit-exact for the same
   implementation and seed).

7. NOTHING IS COMMITTED IN THIS SLICE.
   All three added files are uncommitted working-tree changes; the run artifacts
   live under the gitignored `data/` tree. The next slice's checkpoint decides
   what becomes durable.
```

---

## 13. Final Verdict

```text
H03 Statistical Inference:
PASS

Locked Contract:
VERIFIED

MBB:
PASS

Seed:
PASS

Percentile CI:
PASS

Multiplicity:
PASS (m = 2 Holm-Bonferroni mechanism; real p-value basis not declared)

Inference Artifact:
PASS

Consumer Wiring:
NOT DONE

Real Measurement:
NOT RUN

Qualification:
NOT RUN

Certification:
NOT RUN

Orders:
ZERO
```

```text
Evidence summary (required list)
  producer   src/sigforge/application/h03_statistical_inference.py (run_direction_inference,
             persist_inference_artifact, build_multiplicity_calculation)
  function   moving_block_bootstrap_means · moving_block_resample_indices ·
             derive_h03_seed · percentile_interval · holm_rejections
  validator  validate_inference_artifact · load_inference_artifact
             (plus the reused statistical_contract validator)
  artifact   data/foundation_runs/vs02b-h03/statistical_contract/inference/{long,short}.json
  test       tests/test_h03_statistical_inference.py (37) · tests/test_statistical_contract.py (48)
             · tests/governance (137)

  MBB implementation location      src/sigforge/application/h03_statistical_inference.py
                                   (moving_block_resample_indices,
                                    moving_block_bootstrap_means)
  seed implementation location     same file (seed_material, derive_h03_seed) ->
                                   application/event_qualification_statistics.derive_event_seed
  percentile implementation        same file (percentile_interval) -> np.quantile
  Holm implementation location     same file (holm_rejections,
                                   build_multiplicity_calculation) ->
                                   application/multiplicity_governance.holm_step_down
  artifact persistence location    same file (persist_inference_artifact,
                                   load_inference_artifact)
```

```text
STOP.
No H03 real measurement was entered. Qualification and Certification were not
modified or run. No commit and no push were performed.
```
